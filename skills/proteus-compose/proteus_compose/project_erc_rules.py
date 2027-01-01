"""成品专用的供电和有条件驱动规则。能力、设计声明、测量互不替代。"""
from collections import defaultdict
from math import fsum, isfinite

from .erc_loads import PORT_LIMITS, check_model_supplies
from .erc_stm32 import DATASHEET, NON_FT
from .profiles import canonical_pin
from .project_erc_model import status
from .stm32 import arm_device


PHASES = ('startup', 'mux', 'run', 'powerDown')
SOURCES = {
    'L293D': dict(url='https://www.st.com/resource/en/datasheet/l293d.pdf',
                  section='July 2003 pp. 1–3, Pin connections / Electrical characteristics',
                  scope='ST L293D (Powerdip) / L293DD (SO)，仅静态供电，未核热设计和峰值电流。'),
    'AT89C51': dict(url='https://ww1.microchip.com/downloads/en/DeviceDoc/doc0265.pdf',
                    section='pp. 3, 10 DC Characteristics note 1',
                    scope='稳态灌电流外部限流值，超出 VOL 测试电流后不保证输出低压。'),
    'F401': dict(url='https://www.st.com/resource/en/datasheet/stm32f401cb.pdf',
                 section='DS9716 Rev 11 tables 8, 11, 14, 54',
                 scope='CB/CC PA0、PB6、PB7 数字输入，正常供电，禁用内部上下拉。绝对最大值不作工作条件。'),
    'GPIO': dict(url='https://www.st.com/resource/en/application_note/an4899-stm32-microcontroller-gpio-hardware-settings-and-lowpower-consumption-stmicroelectronics.pdf',
                 section='AN4899 Rev 4 §§5.2.2, 6.3', scope='FT 输入模式与断电条件，具体限值以器件手册为准。'),
    'I2C': dict(url='https://www.nxp.com/docs/en/user-guide/UM10204.pdf',
                section='Rev 7.0 §§3.1.1, 7.1', scope='普通双向 I²C，未校核上升时间或单主无拉伸的推挽 SCL。'),
    'F103': dict(url=DATASHEET,
                 section='DS5319 Rev 20 tables 5, 9, 36', scope='F103C8 标准 GPIO。BOOT0 按最小系统约定另验。'),
    'models': dict(section='Proteus 8.17 / ROOT.DSN DEVICE，erc_loads.check_model_supplies',
                   scope='OLED12864I2C 的 VCC 接 3.3/5 V，MOTOR-PWMSERVO 接 5 V，GND 接地。仅核仿真模型。'),
}
BRIDGE = {
    'DIL16': {'VS': ['8'], 'VSS': ['16'], 'GND': ['4', '5', '12', '13']},
    'SO20W': {'VS': ['10'], 'VSS': ['20'], 'GND': ['4', '5', '6', '7', '14', '15', '16', '17']},
}
PASSIVES = {'BUTTON', 'CAP', 'CRYSTAL', 'LED-GREEN', 'LED-RED', 'POT-HG', 'PULLUP', 'RES'}


def _bridge(c, ref):
    package = c.prop(ref, 'PACKAGE') or 'DIL16'
    pads = BRIDGE.get(package)
    checked = set()
    for name in ('VSS', 'VS', 'GND'):
        ep = c.pin(ref, name)
        pin = c.pins.get(ep, {})
        if ep:
            checked.add(ep)
        voltage = c.volts(ep)
        logic = c.volts(c.pin(ref, 'VSS'))
        supply = c.supply(ep)
        if name == 'GND':
            expected, valid = 'GND, 0 V', supply == 'GND' and voltage == 0
        elif name == 'VSS':
            expected, valid = '4.5 ≤ VSS ≤ 36 V', voltage is not None and 4.5 <= voltage <= 36
        else:
            expected = 'VSS ≤ VS ≤ 36 V'
            valid = voltage is not None and logic is not None and logic <= voltage <= 36
        wired = (ep and not pin['hidden'] and pin['type'] == 'POWER' and supply and
                 c.raw[pin['raw']]['terminals'])
        if not pads:
            ok = None
        elif not wired or sorted(pin['pads']) != sorted(pads[name]):
            ok = False
        elif voltage is None or (name == 'VS' and logic is None):
            ok = None
        else:
            ok = valid
        c.test('MODEL.L293D_SUPPLY', ok, [ep], f'{ref}.{name} 封装焊盘、显式接线或供电条件不符或未知',
               '按 ST 脚位表核对 VS、逻辑电源 VSS 和全部地焊盘。', ref=ref, source='L293D', package=package,
               origin=part_path(c, ref),
               expected=dict(pin=name, pads=pads and pads[name], voltage=expected, visible=True),
               actual=dict(pads=pin.get('pads'), supply=supply, voltage=voltage, vssV=logic, wired=bool(wired)))
    return checked


def part_path(c, ref):
    return next((f'/components/{i}' for i, item in enumerate(c.manifest.get('components', []))
                 if c.units.get(item['ref'], item['ref']) == ref), c.parts[ref]['origin'])


def supplies(c):
    checked = check_model_supplies(c)
    parts = {}
    for ref, part in sorted(c.parts.items()):
        if part['kind'] == 'terminal':
            continue
        device = c.device(ref)
        rules, missing = ['connectivity'], []
        if device == 'L293D':
            checked.update(_bridge(c, ref))
            rules.append('MODEL.L293D_SUPPLY')
            missing.append('thermalAndLoad')
        elif device in ('OLED12864I2C', 'MOTOR-PWMSERVO'):
            rules.append('MODEL.SUPPLY')
            missing.append('physicalRatings')
        elif device in PASSIVES:
            rules.append('passiveTopology')
            missing.append('ratings')
        elif arm_device(device) or device == 'AT89C51':
            if ref not in c.by_node:
                missing.extend(['clock', 'boot', 'reset', 'debug', 'firmwareModes', 'load'])
                c.test('MCU.INTENT', None, [], f'{ref} 缺少节点声明', '提供同版清单或快照，核对启动、复位、时钟和调试脚。',
                       ref=ref, origin=part['origin'], missing=missing.copy())
                if arm_device(device):
                    for label, pin in part['pins'].items():
                        ep = f'{ref}.{label}'
                        if pin['type'] != 'BIDIR' or not label.startswith('P'):
                            continue
                        paths = c.pulls(c.on[ep])
                        if c.volts(ep) == 5 or '5V' in paths.values():
                            c.test('STM32.IO_5V', None, [ep], f'{ep} 的 5 V 路径仍需核对模式',
                                   '按型号、封装和阶段补齐供电及驱动资料。', origin=part['origin'], pulls=paths)
            else:
                rules.append('minimalSystem')
                missing.append('runtimeModes')
                if device != 'AT89C51' or not c.branches:
                    missing.append('totalCurrent')
        else:
            missing.extend(['modelSupply', 'driveCapability', 'ratings'])
            c.test('MODEL.UNKNOWN', None, [], f'{ref} 的 {device} 未登记专用电气规则',
                   '补充准确型号、封装和电气资料。', origin=part_path(c, ref), ref=ref, device=device, missing=missing.copy())
        parts[ref] = dict(device=device, rules=rules, missing=missing, origin=part['origin'])
        for name, pin in part['pins'].items():
            if not pin['hidden'] or pin['type'] != 'POWER':
                continue
            ep = f'{ref}.{name}'
            rail = c.raw[pin['raw']]
            target = part['properties'].get(name, name)
            expected = c.power['bindings'].get(target)
            ok = expected == rail['rail'] if expected else None
            volts = None
            if device == 'AT89C51':
                volts = {'VCC': 5, 'GND': 0}.get(name)
            elif arm_device(device):
                volts = {'VDD': 3.3, 'VSS': 0}.get(name)
            if volts is not None:
                checked.add(ep)
                if ok and rail['voltage'] is None:
                    ok = None
                elif ok:
                    ok = rail['voltage'] == volts
            c.test('HIDDEN.BINDING', ok, [ep], f'{ep} 实际轨与绑定或额定模型供电不一致或缺证',
                   '检查隐藏脚属性、PWRRAILS.DAT 和显式电源。', label=target,
                   expected=dict(rail=expected, nominalV=volts), actual=dict(rail=rail['rail'], voltage=rail['voltage']))
    return checked, parts


def _fields(value, required, allowed, path):
    if not isinstance(value, dict) or not required <= value.keys() <= allowed:
        raise ValueError(f'{path} 需要 {sorted(required)}，仅支持 {sorted(allowed)}')


def _rails(c, row, path):
    rails = row.get('rails', {})
    known = {r['rail'] for r in c.raw.values() if r['rail']}
    if not isinstance(rails, dict) or any(k not in known or type(v) not in (float, int) or
            not 0 <= v <= 1000 or not isfinite(v) or (k == 'GND' and v) for k, v in rails.items()):
        raise ValueError(f'{path}/rails 需要实际轨名、有限非负电压和零参考地')
    return rails


def _modes(c, spec, path):
    states = {}
    if not isinstance(spec, dict) or not spec:
        raise ValueError(f'{path} 需要非空引脚声明')
    for key, row in spec.items():
        ep = c.resolve(key)
        where = f'{path}/{key}'
        if not ep or ep in states:
            raise ValueError(f'{where} 端点未知、歧义或重复')
        _fields(row, {'mode'}, {'mode', 'enable', 'pull', 'level'}, where)
        mode = row['mode']
        kind = c.pins[ep]['type']
        allowed = {'BIDIR': ('input', 'pushPull', 'openDrain', 'triState', 'analog', 'highZ'),
                   'TRISTATE': ('triState',), 'OPEN_DRAIN': ('openDrain',), 'OPEN_COLLECTOR': ('openDrain',),
                   'OUTPUT': ('pushPull',), 'INPUT': ('input', 'analog')}
        ref, label = ep.split('.', 1)
        if c.device(ref) == 'AT89C51' and kind == 'BIDIR':
            allowed['BIDIR'] = ('openDrain', 'input', 'highZ') if label.startswith('P0.') else ('quasi', 'input')
        if mode not in allowed.get(kind, ()):
            raise ValueError(f'{where}/mode {mode!r} 与脚型 {kind} 不符')
        if 'enable' in row and (mode != 'triState' or type(row['enable']) is not bool):
            raise ValueError(f'{where}/enable 只适用于三态使能布尔值')
        if row.get('pull', 'none') not in ('up', 'down', 'none'):
            raise ValueError(f'{where}/pull 需要 up、down 或 none')
        if 'level' in row and (row['level'] not in ('low', 'high') or
                               mode not in ('openDrain', 'pushPull', 'triState', 'quasi') or
                               mode == 'triState' and not row.get('enable')):
            raise ValueError(f'{where}/level 需要有效输出的 low 或 high（开漏释放）')
        states[ep] = row
    return states


def _voltage(c, ep, rails):
    if ep not in c.pins:
        return None
    net = c.raw[c.pins[ep]['raw']]
    return rails.get(net['rail'], net['voltage'])


def _phase_power(c, states, rails, path):
    # 静态供电约定不变，另查阶段电源是否支持所声明的驱动。
    for ref in sorted({ep.split('.')[0] for ep in states}):
        device = c.device(ref)
        if not arm_device(device) and device != 'AT89C51':
            continue
        supply = c.pin(ref, 'VDD' if arm_device(device) else 'VCC')
        voltage = _voltage(c, supply, rails)
        selected = {ep: s for ep, s in states.items() if ep.split('.')[0] == ref}
        active = [ep for ep, s in selected.items() if s['mode'] in ('pushPull', 'quasi') or
                  s['mode'] == 'openDrain' and s.get('level') != 'high' or s.get('enable')]
        nominal = 3.3 if arm_device(device) else 5
        ok = True if voltage == nominal else not active if voltage == 0 else None
        c.test('PHASE.POWER', ok, [supply, *active], f'{ref} 阶段供电与驱动声明冲突或待核',
               '核对隐藏供电绑定和驱动使能时刻。', origin=path,
               expected=dict(nominalV=nominal, driversWhenOff=[]), actual=dict(voltage=voltage, drivers=active))


def _domain(c, ep, state, potentials, rails, pins, origin, ambiguous):
    ref, name = ep.split('.', 1)
    device = c.device(ref)
    if not arm_device(device):
        return
    vdd = _voltage(c, c.pin(ref, 'VDD'), rails)
    potentials = sorted(v for v in potentials if v is not None)
    if not potentials or vdd is not None and max(potentials) <= vdd:
        return
    value = max(potentials)
    ft = device in ('STM32F401CB', 'STM32F401CC') and name in ('PA0', 'PB6', 'PB7')
    mode = state.get('mode')
    non_ft = device == 'STM32F103C8' and name.startswith('P') and ref in c.by_node and (
        canonical_pin({'mcu': c.by_node[ref]}, ep).split('.', 1)[1] in NON_FT)
    reference = _voltage(c, c.pin(ref, 'VREF+'), rails) if ft and name == 'PA0' else vdd
    ok = None
    if not ambiguous and vdd is not None:
        if ft and (value > vdd + 4 or value > 5.5):
            ok = False
        elif (non_ft or ft and mode == 'analog') and reference is not None and value > reference + 0.3:
            ok = False
        elif ft and 2 <= vdd <= 3.6 and value > vdd + 0.3:
            if state.get('pull') in ('up', 'down'):
                ok = False
            elif mode == 'input' and state.get('pull') == 'none':
                ok = True
    c.test('PHASE.DOMAIN', ok, pins, f'{ep} 跨域路径不满足或缺少模式、供电与耐压依据',
           '核对释放电压、内部上下拉、输入模式和上下电时序，数字高电平不代表模拟电压。',
           origin=origin, source=['F401', 'GPIO'] if ft else ['F103'] if non_ft else [],
           expected='输入模式、内部偏置和供电均满足器件条件',
           actual=dict(endpoint=ep, mode=state, vddV=vdd, sourceV=potentials, mixedBias=ambiguous,
                       ft=False if non_ft else True if ft else None))


def _line(c, key, states, rails, origin):
    pins = c.nets[key]
    pp, od, inputs, unknown, bias = [], [], [], [], {}
    high, low, internal_up, internal_down = set(), set(), [], []
    for ep in pins:
        state = states.get(ep, {})
        kind = c.pins[ep]['type']
        mode = state.get('mode', {'INPUT': 'input', 'OUTPUT': 'pushPull', 'OPEN_DRAIN': 'openDrain',
                                  'OPEN_COLLECTOR': 'openDrain'}.get(kind))
        if mode == 'triState':
            mode = {True: 'pushPull', False: 'highZ'}.get(state.get('enable'))
            c.test('PHASE.TRISTATE', True if mode else None, [ep], f'{ep} 缺少三态使能',
                   '声明 enable。', origin=origin, expected='enable', actual=state)
        if mode == 'quasi':
            internal_up.append(ep)
            mode = {'low': 'pushPull', 'high': 'input'}.get(state.get('level'))
        if mode == 'pushPull':
            pp.append(ep)
            if state.get('level') == 'high':
                high.add(ep)
        elif mode == 'openDrain':
            od.append(ep)
        elif mode == 'input':
            inputs.append(ep)
        elif mode is None and kind not in ('PASSIVE', 'POWER'):
            unknown.append(ep)
        if state.get('level') == 'low':
            low.add(ep)
        if state.get('pull') == 'up':
            internal_up.append(ep)
        elif state.get('pull') == 'down':
            internal_down.append(ep)
    passive = []
    for ep in pins:
        if c.pins[ep]['type'] != 'PASSIVE':
            continue
        ref = ep.split('.')[0]
        if c.device(ref) == 'RES' and c.ohms(ref):
            other = next((p for p in c.pair(ref) if p and c.on[p] != key and c.supply(p)), None)
            if other:
                bias[ref] = _voltage(c, other, rails)
                continue
        passive.append(ep)
    direct = c.rail[key]
    voltage = _voltage(c, pins[0], rails) if direct else None
    positive = {v for v in bias.values() if v is not None and v > 0}
    down = bool(0 in bias.values() or internal_down)
    mixed = bool((positive or internal_up) and down or len(positive) > 1)
    uncertain = bool(passive or unknown or None in bias.values() or mixed)
    evidence = dict(pushPull=pp, openDrain=od, inputs=inputs, unknown=unknown, resistorsV=bias,
                    passive=passive, railV=voltage, internalUp=internal_up, internalDown=internal_down)
    # 开漏写高只表示释放。保留上拉判据，争用只考虑仍可能下拉的端点。
    sinking = [ep for ep in od if states.get(ep, {}).get('level') != 'high']
    evidence.update(high=sorted(high), low=sorted(low), released=sorted(set(od) - set(sinking)))
    conflict = (len(pp) > 1 or (pp and direct) or (high and low) or
                (sinking and direct and voltage is not None and voltage > 0))
    unresolved = unknown or (pp and sinking) or (sinking and direct and voltage is None)
    compatible = False if conflict else None if unresolved else True
    c.test('PHASE.CONTENTION', compatible, pins, '存在并联驱动、直连电源或未知输出使能',
           '复核并行输出时序，三态脚须给使能状态。', origin=origin, expected='无同时驱动冲突', actual=evidence)
    pull_unknown = any(ep in states and 'pull' not in states[ep] for ep in pins)
    if od:
        if uncertain or direct:
            valid = None
        elif positive:
            valid = True
        else:
            valid = None if internal_up or pull_unknown or pp else False
        c.test('PHASE.PULLUP', valid, pins, '开漏释放缺少可核对的外部上拉或存在混合偏置',
               '核对正阻值、上拉电源、等效偏置及上升时间。', origin=origin, source='I2C',
               expected='正阻值电阻直连有电的正电源', actual=evidence)
    if inputs:
        if pp or low or (direct and voltage is not None):
            driven = True
        elif uncertain or direct:
            driven = None
        else:
            driven = True if positive or down or internal_up else None if pull_unknown or sinking else False
        c.test('PHASE.INPUT_DRIVE', driven, pins, '输入悬空或尚缺偏置和有效驱动证据',
               '核对输出使能与输入偏置。', origin=origin, expected='有效驱动或确定偏置', actual=evidence)
    potentials = positive | {voltage}
    for ep in pp:
        ref = ep.split('.')[0]
        if ep not in low:
            supply = c.pin(ref, 'VDD') or c.pin(ref, 'VCC')
            potentials.add(_voltage(c, supply, rails))
    for ep in pins:
        if ep in states or ep in unknown:
            _domain(c, ep, states.get(ep, {}), potentials, rails, pins, origin,
                    mixed or bool(passive) or bool(low and not direct))


def _current(c, states, rails, origin, loads):
    groups = defaultdict(list)
    for branch in c.branches:
        if branch['low']:
            groups[branch['port']].append(branch)
    changed = any(row['rail'] in rails and row['voltage'] != rails[row['rail']] for row in c.raw.values())
    for port, group in groups.items():
        if not any(b['io'] in states for b in group):
            continue
        values = []
        missing = loads['ports'][port]['otherOutputs'].copy()
        for branch in group:
            ep = branch['io']
            state = states.get(ep, {})
            level = state.get('level')
            if level is None or changed or branch.get('estimatedMa') is None or ep in missing:
                if ep not in missing:
                    missing.append(ep)
            elif level == 'low':
                values.append(branch['estimatedMa'])
        subtotal = fsum(values)
        limit = PORT_LIMITS[port]
        ok = False if subtotal > limit else None if missing else True
        c.test('PHASE.PORT_CURRENT', ok, [b['io'] for b in group], f'{port} 灌电流估算超限或缺证',
               '补齐该阶段灯组状态、供电和负载。', origin=origin, severity='warning', source='AT89C51',
               expected=dict(limitMa=limit), actual=dict(estimatedMa=None if missing else subtotal,
                                                         knownSubtotalMa=subtotal, missing=missing))


def phases(c, conditions, loads):
    result = {name: dict(status='untested', reason='未声明该阶段') for name in PHASES}
    if conditions is None:
        return result
    _fields(conditions, {'schemaVersion', 'phases'}, {'schemaVersion', 'phases', 'firmwareSha256'}, '/')
    if type(conditions['schemaVersion']) is not int or conditions['schemaVersion'] != 1:
        raise ValueError('/schemaVersion 需要整数 1')
    fw = conditions.get('firmwareSha256', {})
    if not isinstance(fw, dict):
        raise ValueError('/firmwareSha256 需要按位号声明固件摘要')
    for ref, sha in fw.items():
        if (ref not in c.firmware or not isinstance(sha, str) or len(sha) != 64 or
                any(ch not in '0123456789abcdef' for ch in sha)):
            raise ValueError(f'/firmwareSha256/{ref} 位号或摘要无效')
        actual = c.firmware[ref].get('sha256')
        c.test('PHASE.FIRMWARE', actual == sha if actual else None, [], f'{ref} 声明所依据的固件摘要不符或缺失',
               '核对实际固件。', ref=ref, origin=f'/firmwareSha256/{ref}', expected=sha, actual=actual)
    stages = conditions['phases']
    if not isinstance(stages, dict) or not stages or stages.keys() - set(PHASES):
        raise ValueError(f'/phases 需要一个或多个阶段 {PHASES}')
    for name in PHASES:
        if name not in stages:
            continue
        row, path = stages[name], '/phases/' + name
        _fields(row, {'source', 'pins'}, {'source', 'pins', 'rails'}, path)
        if not isinstance(row['source'], str) or not row['source'].strip():
            raise ValueError(f'{path}/source 缺少声明来源')
        rails = _rails(c, row, path)
        states = _modes(c, row['pins'], path + '/pins')
        start, c.phase = len(c.assessments), name
        keys = sorted({c.on[ep] for ep in states})
        if name in ('startup', 'powerDown'):
            required = {c.raw[c.pins[p]['raw']]['rail'] for ep in states
                        for p in [c.pin(ep.split('.')[0], 'VDD') or c.pin(ep.split('.')[0], 'VCC')] if p}
            for ep in states:
                required.add(c.raw[c.pins[ep]['raw']]['rail'])
            for key in keys:
                for ref in c.pulls(key):
                    required.update(c.raw[c.pins[p]['raw']]['rail'] for p in c.pair(ref) if c.supply(p))
            missing = sorted(required - {'GND', None} - rails.keys())
            if missing:
                c.test('PHASE.RAILS', None, states, '缺少阶段供电状态，额定值不能代表上下电时序',
                       '显式给出对应电源电压。', origin=path, expected=missing, actual=rails)
                rails = rails | dict.fromkeys(missing)
        _phase_power(c, states, rails, path)
        for key in keys:
            _line(c, key, states, rails, path)
        _current(c, states, rails, path, loads)
        result[name] = dict(status=status(c.assessments[start:]), source=row['source'], pins=states, rails=rails,
                            nets=sorted({c.pins[p]['raw'] for p in states}))
        c.phase = None
    return result
