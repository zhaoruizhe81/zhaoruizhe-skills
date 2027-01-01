"""只读映射 extract。保留真实轨名、单端网和库焊盘，另建供旧 ERC 使用的视图。"""
from collections import Counter, defaultdict
from copy import copy

from .evidence_io import fingerprint
from . import erc
from .erc_loads import quantity
from .erc_stm32 import check_stm32
from .profiles import canonical_pin, profile_for
from .stm32 import arm_device


def nodes(manifest):
    if 'mcu' in manifest:
        return [(manifest['mcu'], '/mcu')]
    return [(node, f'/nodes/{i}') for i, node in enumerate(manifest.get('nodes', []))]


def _view(data, manifest):
    components, omitted, raw, by_id = {}, [], {}, {}
    power = data['power']
    # 只有旧单电源清单允许把缺省 VCC/VDD 和 +5V 投影到同一 VCC。
    legacy = (manifest.get('schemaVersion') in (1, 2) and not power['rails'] and
              not any(arm_device(x['device']) for x in data['components']))
    merged = {}
    for net in data['nets']:
        rail, key = net['rail'], net['id']
        rec = power['rails'].get(rail)
        voltage = quantity(rec.split(',')[0], {'': 1}) if rec else None
        supply = None
        if rail:
            if not power['rails']:
                voltage = {'GND': 0, '+5V': 5, 'VCC/VDD': 5 if legacy else None}.get(rail)
            supply = {'GND': 'GND', 'VCC/VDD': '3V3', '+5V': '5V'}.get(rail, rail)
            if legacy and rail in ('+5V', 'VCC/VDD'):
                supply = 'VCC'
            elif rail == 'VCC/VDD' and not manifest:
                supply = {3.3: '3V3', 5: '5V'}.get(voltage, rail)
        view_id = 'VCC' if legacy and supply == 'VCC' else key
        raw[key] = dict(rail=rail, voltage=voltage, view=view_id, pins=sorted(net['pins']),
                        terminals=sorted(net['terminals']), source='PWRRAILS.DAT' if rec else
                        'manifest:single-5V' if legacy and rail else '817-default' if rail else None)
        row = merged.setdefault(view_id, dict(id=view_id, supply=supply, pins=[]))
        if rail and not legacy:
            row['voltage'] = voltage
        by_id[key] = row

    for section in ('components', 'generators', 'terminals'):
        for i, item in enumerate(data[section]):
            ref = item['ref']
            if ref in components:
                raise ValueError(f'重复位号 {ref}')
            part = components[ref] = dict(device=item['device'], part=item['part'], kind=item['kind'],
                                          properties=item['properties'], origin=f'/extract/{section}/{i}', pins={})
            for pin in item['pins']:
                name, net = pin['name'], pin['net']
                ep = f'{ref}.{name}'
                if pin['role'] == 'unbonded':
                    if raw[net]['pins'] != [ep] or raw[net]['terminals'] or raw[net]['rail']:
                        raise ValueError(f'未引出脚存在连接 {ep}')
                    omitted.append(ep)
                    continue
                if (ref if section == 'terminals' else ep) not in raw[net][
                        'terminals' if section == 'terminals' else 'pins']:
                    raise ValueError(f'{ep} 与 extract 网络 {net} 记录不符')
                row = by_id[net]
                row['pins'].append(ep)
                part['pins'][name] = dict(number=pin['number'], type=pin['type'], pads=pin['pads'],
                                          hidden=pin['role'] != 'visible', net=row['id'], raw=net)
    view = dict(manifest=manifest, components=components, nets=[v for v in merged.values() if v['pins']])
    return view, raw, omitted, legacy


class Circuit(erc._Circuit):
    """沿用 check 的拓扑、判定和限值，额外保留每个节点、阶段的通过证据。"""
    prefix = ''
    node_path = None
    phase = None

    def __init__(self, data, manifest):
        view, self.raw, self.unbonded, self.legacy = _view(data, manifest)
        self.power = data['power']
        self.firmware = {row['ref']: row for row in data['firmware']}
        self.node_checks = {}
        self.clock_inputs = {}
        self.assessments = []
        self.covered = defaultdict(set)
        super().__init__(view)
        by_unit = defaultdict(list)
        for ref in self.parts:
            if ':' in ref:
                by_unit[ref.split(':')[0]].append(ref)
        self.units = {name: refs[0] for name, refs in by_unit.items() if len(refs) == 1}
        for name, refs in by_unit.items():
            if len(refs) > 1:
                self.test('MODEL.UNITS', None, [], f'{name} 多单元与清单位号的对应关系待核',
                          '按单元核对封装和共享电源。', ref=name, units=refs)
        self.by_node = {node['ref']: node for node, _ in nodes(manifest)}

    def test(self, rule, ok, pins, message, suggestion, *, origin=None, severity='error', **evidence):
        pins = sorted(set(filter(None, pins)))
        if rule == 'NET.INPUT_DRIVE' and len(pins) == 1 and pins[0] in self.clock_inputs:
            ep = pins[0]
            origin = self.clock_inputs[ep] + '/clockSource'
            message = f'{ep} 选用 HSI 后仍为 Proteus 模型的悬空输入'
            suggestion = '核对 OSCIN 的闲置偏置，复查原生 ERC 的 UNDRIVEN 行。'
            evidence.update(expected='有效驱动或偏置', actual=dict(type='INPUT', pins=pins, clockSource='HSI'))
        if self.node_path:
            if origin and origin.startswith('/mcu'):
                origin = self.node_path + origin[4:]
            elif origin == '/vccRail' and self.prefix:
                origin = self.node_path + '/vccRail'
            elif origin != '/vccRail':
                origin = self.node_path
            if origin.endswith('/minimalSystem') and self.prefix:
                origin = self.node_path + '/prefix'
            if self.prefix:
                for key in ('component', 'crystal'):
                    if key in evidence:
                        evidence[key] = self.prefix + evidence[key]
                message = message.replace('SYS', self.prefix + 'SYS')
                suggestion = suggestion.replace('SYS', self.prefix + 'SYS')
        level = 'pass' if ok is True else 'untested' if ok is None else severity
        if self.phase:
            evidence['phase'] = self.phase
        terminal = evidence.get('terminal')
        if terminal in self.pins and 'expectedRail' in evidence:
            branch = [p for p in pins if p in self.pins and p != terminal]
            evidence['expected'] = dict(branchTo=evidence['expectedRail'], value=evidence['expected'],
                                        terminalConnectedTo=evidence['component'])
            evidence['actual'] = dict(value=evidence['actual'], terminalRail=self.supply(terminal),
                                      terminalNet=self.pins[terminal]['raw'],
                                      branch={p: dict(net=self.pins[p]['raw'], rail=self.supply(p)) for p in branch})
        row = dict(rule=rule, status=level, pins=pins, origin=origin, evidence=evidence)
        if self.node_path:
            self.node_checks[self.mcu['ref']]['checks'].append(row)
        if self.phase or rule.startswith(('MODEL.', 'HIDDEN.', 'MANIFEST.', 'SNAPSHOT.')):
            self.assessments.append(row)
        for ep in pins:
            if ep in self.pins:
                self.covered[self.pins[ep]['raw']].add(rule)
        super().test(rule, ok, pins, message, suggestion, origin=origin, severity=severity, **evidence)
        if ok is not True:
            issue = self.issues[-1]
            issue['nets'] = sorted({self.pins[ep]['raw'] for ep in issue['pins']})
            if self.node_path:
                issue['node'] = self.mcu['ref']
            ref = evidence.get('ref') or issue.get('node')
            if ref and ref not in issue['refs']:
                issue['refs'] = sorted([ref, *issue['refs']])
            if self.phase:
                issue['phase'] = self.phase

    def supply_terminals(self, key):
        rail = self.rail[key]
        if self.manifest and rail in (None, '3V3', '5V', 'GND', 'VCC'):
            return super().supply_terminals(key)
        # 裸工程没有清单的端子命名约定。直接使用读取器已核实的实际绑定。
        terminals = {ep: rail for ep in self.nets[key] if self.parts[ep.split('.')[0]]['kind'] == 'terminal'}
        if rail:
            actual = self.volts(self.nets[key][0])
            expected = erc.VOLTAGES.get(rail)
            ok = None if actual is None else expected is None or expected == actual
            self.test('NET.VOLTAGE', ok, self.nets[key], f'{rail} 电压未知或与标称值不同',
                      '提供供电约束和绑定。', actual=actual, expected=expected, rail=rail)
        return terminals

    def pin(self, ref, name):
        if self.prefix and ref.startswith('SYS'):
            ref = self.prefix + ref
        return super().pin(ref, name)

    def resolve(self, text):
        if not isinstance(text, str) or '.' not in text:
            return None
        ref, name = text.split('.', 1)
        ref = self.units.get(ref, ref)
        node = self.by_node.get(ref)
        if node:
            name = node.get('pinAliases', {}).get(name.upper(), name)
        part = self.parts.get(ref, {})
        target = f'{ref}.{name}'
        if target in self.pins:
            return target
        hits = []
        for label, pin in part.get('pins', {}).items():
            ep = f'{ref}.{label}'
            if (name in pin['pads'] or label.upper() == name.upper() or
                    node and canonical_pin({'mcu': node}, ep) == canonical_pin({'mcu': node}, target)):
                hits.append(ep)
        return hits[0] if len(hits) == 1 else None

    def volts(self, ep):
        return self.raw[self.pins[ep]['raw']]['voltage'] if ep in self.pins else None

    def systems(self):
        for node, path in nodes(self.manifest):
            ref = node['ref']
            local = copy(self)
            local.mcu, local.node_path = node, path
            local.prefix = prefix = node.get('prefix', '')
            local.manifest = dict(self.manifest, mcu=node)
            self.node_checks[ref] = dict(origin=path, device=node['device'], prefix=prefix, checks=[])
            # 让原 STM32 规则只看到这个节点的 SYS* 元件，端点始终保留成品位号。
            if prefix:
                local.parts = {k: v for k, v in self.parts.items() if not k.startswith('SYS')}
                local.parts.update({k[len(prefix):]: v for k, v in self.parts.items() if k.startswith(prefix + 'SYS')})
            if arm_device(node['device']):
                profile = profile_for(local.manifest)
                expected = profile.get('package')
                if expected and 'onboard' not in profile:
                    actual = self.prop(ref, 'PACKAGE')
                    local.test('MCU.PACKAGE', actual == expected == node.get('package', expected), [],
                               f'{ref} 封装与配置不符', '核对器件型号和 PACKAGE。',
                               origin='/mcu/package' if 'package' in node else '/mcu/profile',
                               expected=expected, actual=actual, declared=node.get('package'))
                check_stm32(local)
                # HSI 允许不接晶振，但 8.17 的 OSCIN_PD0 仍是要求驱动的 INPUT。
                for ep, role in list(self.system_pins.items()):
                    if role == 'unusedClock' and ep.startswith(ref + '.') and self.pins[ep]['type'] == 'INPUT':
                        self.clock_inputs[ep] = path
                        del self.system_pins[ep]
            elif node['device'] == self.device(ref) == 'AT89C51':
                if node.get('minimalSystem'):
                    local.minimal(node)
            else:
                local.test('MCU.MODEL', False, [], f'{ref} 型号不符', '核对位号与型号。',
                           expected=node['device'], actual=self.device(ref))
            fw = self.firmware.get(ref, {})
            if 'firmware' in node:
                program = node['firmware'].rsplit('/', 1)[-1]
                local.test('MCU.PROGRAM', fw.get('program') == program, [], f'{ref} 固件文件名不符',
                           '核对 PROGRAM。', origin='/mcu/firmware', expected=program, actual=fw.get('program'))
            if 'firmwareSha256' in node:
                expected = node['firmwareSha256']
                local.test('MCU.FIRMWARE', fw.get('sha256') == expected if fw.get('sha256') else None, [],
                           f'{ref} 固件摘要不符或缺失', '核对相邻固件。', origin='/mcu/firmwareSha256',
                           expected=expected, actual=fw)
            self.node_checks[ref]['status'] = status(self.node_checks[ref]['checks'])
        if self.manifest.get('modules'):
            # modules() 已包含最小系统检查，上面按位号检查过一次。
            modules = copy(self)
            modules.mcu = {}
            modules.modules()

    def compare_manifest(self):
        for i, spec in enumerate(self.manifest.get('components', [])):
            ref = self.units.get(spec['ref'], spec['ref'])
            props = {k.upper(): v for k, v in spec.get('properties', {}).items()}
            if 'value' in spec:
                props['VALUE'] = spec['value']
            if 'package' in spec:
                props['PACKAGE'] = spec['package']
            expected = [spec['device'].upper(), spec.get('part', 'A'), props]
            actual = [self.device(ref), self.parts.get(ref, {}).get('part'), {k: self.prop(ref, k) for k in props}]
            self.test('MANIFEST.COMPONENT', expected == actual, [], f'{ref} 型号、单元或属性不符',
                      '核对器件声明。', origin=f'/components/{i}', ref=ref, expected=expected, actual=actual)
        for i, module in enumerate(self.manifest.get('modules', [])):
            keys = module['type'] == 'keys'
            field = 'pullOhm' if keys else 'resistanceOhm'
            for j in range(module['count']):
                ref = f'R{j + (9 if keys else 1)}'
                self.test('MANIFEST.RESISTANCE', self.ohms(ref) == module[field], self.pair(ref),
                          f'{ref} 与模块声明阻值不符', '核对电阻值。', origin=f'/modules/{i}/{field}',
                          expected=module[field], actual=self.ohms(ref), ref=ref)
        vcc = self.manifest.get('vccRail', '5V' if any(arm_device(n['device']) for n in self.by_node.values()) else 'VCC')
        groups = [(f'/nets/{i}', n['pins'] if isinstance(n, dict) else n)
                  for i, n in enumerate(self.manifest.get('nets', []))]
        for k, rail in (('power_pins', vcc), ('ground_pins', 'GND')):
            groups.extend((f'/{k}/{i}', [rail, p]) for i, p in enumerate(self.manifest.get(k, [])))
        for path, group in groups:
            rail = next((vcc if p == 'VCC' else p for p in group if p in erc.VOLTAGES), None)
            pins = [self.resolve(p) for p in group if p not in erc.VOLTAGES]
            keys = {self.on[p] for p in pins if p}
            actual = {k: self.rail[k] if self.rail[k] else self.nets[k] for k in sorted(keys)}
            ok = (None not in pins and len(keys) == 1 and
                  next(iter(actual.values())) == (rail or sorted(pins)))
            self.test('MANIFEST.NET', ok, pins, f'{path} 成品网络与声明不同',
                      '核对实际端点和供电绑定。', origin=path, expected=group, actual=actual)

    def compare_snapshot(self, snapshot):
        if not snapshot:
            return
        expected = {ref: item for ref, item in snapshot['components'].items() if item['kind'] != 'terminal'}

        def unit(ref):
            name = ref.split(':')[0]
            return name if self.units.get(name) == ref else ref

        actual = {unit(ref): item for ref, item in self.parts.items() if item['kind'] != 'terminal'}
        for ref in sorted(expected.keys() | actual.keys()):
            a, b = expected.get(ref, {}), actual.get(ref, {})
            differences = {}
            for k in ('device', 'part', 'kind'):
                if a.get(k) != b.get(k):
                    differences[k] = [a.get(k), b.get(k)]
            for k, v in a.get('properties', {}).items():
                if b.get('properties', {}).get(k) != v:
                    differences['properties/' + k] = [v, b.get('properties', {}).get(k)]
            for name in sorted(a.get('pins', {}).keys() | b.get('pins', {}).keys()):
                x, y = a.get('pins', {}).get(name, {}), b.get('pins', {}).get(name, {})
                vals = [tuple(p.get(k) for k in ('type', 'number', 'hidden')) for p in (x, y)]
                if vals[0] != vals[1] or ('numbers' in x and sorted(x['numbers']) != sorted(y.get('pads', []))):
                    differences['pins/' + name] = [x, y]
            self.test('SNAPSHOT.PART', not differences, [], f'{ref} 与真库快照不一致', '核对库和工程版本。',
                      origin=f'/components/{ref}', ref=ref, differences=differences)

        def signature(parts, rows):
            result = Counter()
            for n in rows:
                ends = []
                for ep in n['pins']:
                    ref, pin = ep.split('.', 1)
                    part = parts[ref]
                    if part['kind'] == 'terminal':
                        # 端子位号按解析顺序生成。比较种类、实际标签和个数。
                        label = part['properties'].get('LABEL') or ('+5V' if part['device'] == 'POWER' else '')
                        ends.append('@' + part['device'] + ':' + label)
                    else:
                        ends.append(unit(ref) + '.' + pin)
                result[(n['supply'], tuple(sorted(ends)))] += 1
            return result

        a = signature(snapshot['components'], snapshot['nets'])
        b = signature(self.parts, [dict(supply=self.rail[k], pins=p) for k, p in self.nets.items()])
        self.test('SNAPSHOT.NETS', a == b, [], '快照网络、供电或端子与成品不同', '按端点多重集复核接线。',
                  origin='/nets', missing=list((a - b).elements()), extra=list((b - a).elements()))
        for i, net in enumerate(snapshot['nets']):
            if not net['supply'] or 'voltage' not in net:
                continue
            keys = [k for k in self.nets if self.rail[k] == net['supply']]
            values = [self.voltage.get(k) for k in keys]
            ok = None if None in values else values == [net['voltage']]
            self.test('SNAPSHOT.VOLTAGE', ok, [p for k in keys for p in self.nets[k]],
                      f"{net['supply']} 绑定电压与真库快照不符或缺失", '核对 PWRRAILS.DAT。',
                      origin=f'/nets/{i}/voltage', expected=net['voltage'], actual=values)

    def binding(self, conditions):
        # 豁免绑定整图，包括未参与本条规则的其他网络。排除文件偏移及自动网号。
        nets = sorted((str(n['rail']), sorted(n['pins']), sorted(n['terminals'])) for n in self.raw.values())
        parts = {ref: [p['device'], p['part'], p['properties'],
                       {k: [v['type'], v['hidden'], v['pads']] for k, v in p['pins'].items()}]
                 for ref, p in self.parts.items()}
        return fingerprint(['project-erc/1', self.manifest, parts, nets, self.power, self.firmware, conditions])


def status(rows):
    states = {row['status'] for row in rows}
    if 'error' in states:
        return 'fail'
    return 'untested' if not states or 'untested' in states else 'pass'
