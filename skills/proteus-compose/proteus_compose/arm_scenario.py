"""Build a typed, package-checked STM32 stimulus plan. No emulator imports."""
from .validation import choice as _choice, fields as _fields
from . import peripherals, keypad
from .arm_backend import ArmPlan, SRAM
from .arm_gpio import label
from .signals import CircuitMap


def _int(value, path, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f'{path}: 应为 {lo}..{hi} 的整数')
    return value


def _pulls(mapping):
    parts = {c['ref']: c['device'] for c in mapping.manifest.get('components', [])}
    result = {}
    for net in mapping.nets:
        for ep in net.pins:
            if ep not in mapping.pins:
                continue
            for other in net.pins:
                ref, _, side = other.partition('.')
                if parts.get(ref) == 'PULLUP' and side == '2':
                    if any(n.supply == '3V3' and ref+'.1' in n.pins for n in mapping.nets):
                        result[label(mapping.pins[ep])] = 1
    return result


def _actions(items, mapping, duration, matrix):
    result, seen, keys, state = [], set(), set(), {}
    pins = {mapping.pin(ep): d for d in mapping.devices.values() for ep in peripherals.endpoints(d)}
    prev = -1
    for i, item in enumerate(items):
        path = f'/actions/{i}'
        if not isinstance(item, dict):
            raise ValueError(f'{path}: 应为对象')
        d = peripherals.lookup(mapping, item, path) if 'peripheral' in item else None
        key = d and d['type'] == 'matrix_keypad'
        _fields(item, path, ['atMs', 'peripheral' if d else 'pin', 'state']+(['key'] if key else []))
        at = _int(item['atMs'], path+'/atMs', max(0, prev), duration-1)
        if at != prev:
            if matrix:
                keypad.switches(keypad.layout(mapping.devices[matrix['id']], mapping), keys)
            seen.clear()
        prev = at
        rec = {'index': i, 'requestedUs': at*1000, 'state': item['state']}
        if d:
            _choice(d['type'], path, ('button','matrix_keypad'))
            _choice(item['state'], path+'/state', ('pressed','released'))
            rec['peripheral'] = d['id']
        if key:
            k = item['key']
            loc = [(r, row.index(k)) for r,row in enumerate(matrix['keys']) if k in row]
            if not loc or (k in keys) == (item['state'] == 'pressed'):
                raise ValueError(f'{path}: 键名无效或状态重复')
            r, j = loc[0]
            keys.symmetric_difference_update([k])
            uid = ('matrix', k)
            rec.update(pin=matrix['columns'][j], row=matrix['rows'][r], key=k, drive=None)
        else:
            pin = mapping.pin(d['pin'] if d else item['pin'])
            if pin in pins and pins[pin]['type'] != 'button':
                raise ValueError(f'{path}: 禁止向输出或矩阵扫描线施加激励')
            uid = label(pin)
            if not d:
                _choice(item['state'], path+'/state', ('low','high','released'))
            drive = int(d['active']=='high') if d else int(item['state']=='high')
            if item['state'] == 'released':
                drive = None
            if state.get(uid) == drive:
                raise ValueError(f'{path}: 重复输入状态')
            state[uid] = drive
            rec.update(pin=uid, drive=drive)
        if uid in seen:
            raise ValueError(f'{path}: 同一时刻重复驱动')
        seen.add(uid)
        result.append(rec)
    if matrix:
        keypad.switches(keypad.layout(mapping.devices[matrix['id']], mapping), keys)
    return result


def compile_plan(manifest, spec, image):
    _fields(spec, '', ('name','durationMs','expect'), ('schemaVersion','actions','peripherals','bus','sensors','hseHz'))
    if type(spec.get('schemaVersion', 2)) is not int or spec.get('schemaVersion', 2) != 2:
        raise ValueError('STM32 需要场景 v2')
    if not isinstance(spec['name'], str) or not spec['name'].strip():
        raise ValueError('/name: 场景名为空')
    duration = _int(spec['durationMs'], '/durationMs', 1, 60000)
    for name in ('actions','peripherals','expect'):
        if not isinstance(spec.get(name, []), list):
            raise ValueError(f'/{name}: 应为数组')
    if not spec['expect']:
        raise ValueError('/expect: 缺少断言')
    mcu = manifest['mcu']
    hse = mcu.get('clockSource') == 'HSE' or mcu['device'] == 'BLUEPILL'
    mapping = CircuitMap(manifest)
    profile = mapping.profile
    f401 = profile['architecture'] == 'cortex-m4'
    hz = spec.get('hseHz', mcu['clockHz'] if hse else 0)
    if f401:
        lo, hi = profile['hseRangeHz']
        if type(hz) is not int or hz and not (hse and lo <= hz <= hi):
            raise ValueError(f'/hseHz: HSE 电路允许 {lo}..{hi} Hz，0 表示振荡器缺失')
    elif type(hz) is not int or hz not in ((0, 4000000, 8000000) if hse else (0,)):
        raise ValueError('/hseHz: 仅 HSE 电路可做 4/8 MHz 外部时钟对照，0 表示振荡器缺失')
    mapping.initial = {port: 0xffff for port in mapping.ports}
    # The test bench adds external sources without changing the proven schematic.
    mapping.manifest = dict(manifest, peripherals=spec.get('peripherals', []))
    mapping.devices = peripherals.bind(mapping)
    osc = {'PH0','PH1'} if f401 else {'PD0','PD1'}
    blocked = {'PA13', 'PA14', 'PB2'} | (osc if hse else set())
    pads = {label(p) for p in mapping.pins.values() if p.name not in mapping.fixed} - blocked
    matrix = None
    occupied = set()
    for d in mapping.devices.values():
        occupied.update(label(mapping.pin(x)) for x in peripherals.endpoints(d))
        if d['type']=='matrix_keypad':
            matrix = dict(d, **{k:[label(mapping.pin(x)) for x in d[k]] for k in ('rows','columns')})
    actions = _actions(spec.get('actions', []), mapping, duration, matrix)
    occupied.update(a['pin'] for a in actions)
    bus, sensors = spec.get('bus', {}), spec.get('sensors', {})
    from .arm_bus import Bus
    from .arm_sensors import Sensors
    options = {'f401': True} if f401 else {}
    compiled_bus = Bus(bus, **options)
    bus_pins = compiled_bus.pins
    if occupied.intersection(bus_pins):
        raise ValueError('/bus: 与其他激励或数字外设重复占用引脚')
    occupied.update(bus_pins)
    Sensors(sensors, **options)
    for group, fields in [('ds18b20',('pin',)), ('dht11', ('pin',)), ('adc', ())]:
        conf = sensors.get(group)
        if conf is None:
            continue
        pins = [conf[k] for k in fields]
        if group == 'adc':
            ch = conf['channel']
            if f401:
                from .arm_sensors import adc_pin
                pins = [adc_pin(ch)]
            else:
                pins = ['PA'+str(ch) if ch < 8 else 'PB'+str(ch-8)]
        if occupied.intersection(pins) or len(pins) != len(set(pins)):
            raise ValueError(f'/{group}: 重复占用引脚')
        occupied.update(pins)
    if not occupied <= pads:
        raise ValueError(f'封装未引出、已固定或系统保留的 GPIO {sorted(occupied-pads)}')
    watch = set()
    for i,r in enumerate(spec['expect']):
        where = f'/expect/{i}'
        if not isinstance(r, dict):
            raise ValueError(f'{where}: 应为对象')
        if 'peripheral' in r:
            peripherals.validate_rule(mapping, r, where, duration)
            continue
        kind = r.get('type')
        if kind == 'ram':
            _fields(r, where, ('type','address'), ('value','written'))
            p = _int(r['address'], where, SRAM, SRAM+profile['sramBytes']-4)
            if p % 4:
                raise ValueError(f'{where}: RAM 观察地址必须按字对齐')
            if 'written' in r:
                if r['written'] is not False or 'value' in r:
                    raise ValueError(f'{where}: RAM 断言须指定 value 或单独指定 written=false')
            else:
                _int(r.get('value'), where, 0, 0xffffffff)
            watch.add(p)
        elif kind == 'port':
            _fields(r, where, ('type','port','mask','value','fromMs','untilMs'))
            _choice(r['port'], where, tuple(mapping.ports.values()))
            mask = _int(r['mask'], where, 1, 65535)
            if (_int(r['value'], where, 0, 65535) & ~mask or
                    any(r['port']+str(i) not in pads for i in range(16) if mask & 1 << i)):
                raise ValueError(f'{where}: GPIO 掩码超出封装或期望值范围')
            _int(r['untilMs'], where, _int(r['fromMs'], where, 0, duration-1)+1, duration)
        elif kind == 'clock':
            _fields(r, where, ('type','source','hclkHz','pclk1Hz','pclk2Hz','tim2Hz'))
            _choice(r['source'], where, ('HSI','HSE','PLL'))
            for k in ('hclkHz','pclk1Hz','pclk2Hz','tim2Hz'):
                _int(r[k], where, 1, 84000000 if f401 else 72000000)
        elif kind in ('systick','timer'):
            fields = ('reload',) if kind == 'systick' else ('psc','arr','ccr')
            _fields(r, where, ('type','periodNs','toleranceNs',*fields))
            for k in fields:
                limit = 0xffffffff if f401 and k in ('arr','ccr') else 65535
                _int(r[k], where, 0, 0xffffff if kind=='systick' else limit)
            _int(r['toleranceNs'], where, 0, _int(r['periodNs'], where, 1, 10**10)-1)
        elif kind == 'exti':
            _fields(r, where, ('type','pin','edge','count','responsePin','withinUs'))
            _choice(r['edge'], where, ('falling','rising'))
            _int(r['count'], where, 1, 10000)
            _int(r['withinUs'], where, 1, 10000000)
        elif kind in ('ssd1306','lcd1602'):
            from .arm_display import validate_rule
            validate_rule(r, where)
            if kind == 'lcd1602' and not set(r['data']) <= pads:
                raise ValueError(f'{where}/data: 数据线使用未引出或保留引脚')
        elif kind in ('stepper','servo','dc_motor'):
            from .arm_motors import validate_rule
            validate_rule(r, where)
            if r['untilMs'] > duration:
                raise ValueError(f'{where}: 窗口超出仿真时间')
        elif kind in ('uart','i2c','spi'):
            from .arm_bus import validate_rule
            validate_rule(r, where, **options)
            if 'model' in r and not compiled_bus.has_model(kind, r.get('address')):
                raise ValueError(where+'/model: 该设备未配置寄存器模型')
        elif kind in ('ds18b20','dht11','adc'):
            from .arm_sensors import validate_rule
            validate_rule(r, where, **options)
        else:
            raise ValueError(f'{where}: 未知断言 {kind!r}')
        for k in ('pin','responsePin','dirPin','stepPin','pwmPin','enable','rs'):
            if k in r and r[k] not in pads:
                raise ValueError(f'{where}/{k}: 无可用引脚 {r[k]}')
    return mapping, ArmPlan(image, duration, hz, pads, _pulls(mapping), actions, matrix, bus, sensors,
                            sorted(watch), f401, profile['programBytes'], profile['sramBytes'])
