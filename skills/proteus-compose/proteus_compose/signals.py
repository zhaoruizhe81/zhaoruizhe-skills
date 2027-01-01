"""端口、物理脚号和网络的同一份索引。建图和采样共享，不依赖 Proteus。"""
from __future__ import annotations

from dataclasses import dataclass

from .evidence_io import fingerprint
from .profiles import canonical_pin, profile_for
from .stm32 import is_arm, oscillator, supply_pins


@dataclass(frozen=True)
class Pin:
    port: str
    bit: int
    number: int

    @property
    def name(self):
        return f'{self.port}.{self.bit}'

    @property
    def mask(self):
        return 1 << self.bit


@dataclass(frozen=True)
class Connection:
    origin: str
    pins: tuple[str, ...]
    name: str | None = None

    @property
    def supply(self):
        return next((p for p in self.pins if p in ('VCC', 'GND', '3V3', '5V')), None)


class CircuitMap:
    def __init__(self, manifest):
        self.manifest = manifest
        self.profile = None
        self.ports = {}
        self.pins = {}
        self.keys = {}
        self.uses = {}
        self.nets = []
        self.aliases = {}
        self.fixed = set()
        self.initial = {}
        if 'mcu' in manifest:
            self.profile = profile_for(manifest)
            ref = manifest['mcu']['ref']
            for port, data in self.profile['ports'].items():
                label = f'{ref}.{port}'
                self.ports[label] = port
                if not is_arm(manifest):
                    self.initial[label] = 0xFF
                for bit, number in enumerate(data['pins']):
                    if number is None:
                        continue
                    pin = Pin(label, bit, number)
                    self.pins[pin.name] = pin
        for i, module in enumerate(manifest.get('modules', [])):
            self._module(module, f'/modules/{i}')
        for i, item in enumerate(manifest.get('nets', [])):
            pins = item if isinstance(item, list) else item['pins']
            name = None if isinstance(item, list) else item['name']
            self._add(f'/nets/{i}', pins, name)
        for key, rail in (('power_pins', 'VCC'), ('ground_pins', 'GND')):
            for i, ep in enumerate(manifest.get(key, [])):
                self._add(f'/{key}/{i}', (rail, ep))
        from .peripherals import bind
        self.devices = bind(self)

    def _add(self, origin, pins, name=None):
        ends = tuple(self.manifest.get('vccRail', '5V') if ep == 'VCC' and is_arm(self.manifest) else canonical_pin(self.manifest, ep)
                     for ep in pins)
        net = Connection(origin, ends, name)
        self.nets.append(net)
        members = [self.pins[ep] for ep in ends if ep in self.pins]
        if net.supply or len(members) > 1:
            self.fixed.update(pin.name for pin in members)
        if len(members) == 1 and not net.supply:
            for ep in ends:
                self.aliases[ep] = members[0]
            if name:
                self.aliases['net:' + name] = members[0]

    def _module(self, module, origin):
        port = f"{module['target']}.{module['port']}"
        low = module['active'] == 'low'
        for i in range(module['count']):
            io = f"{port}.{i + module['start']}"
            self.uses[io] = module['type']
            if module['type'] == 'keys':
                key, res = f'K{i+1}', f'R{i+9}'
                pin = self.pins[io]
                self.keys[key] = self.keys[f"{module['id']}.{key}"] = (pin, low)
                if not low:
                    self.initial[port] &= ~pin.mask
                self._add(origin, (io, f'{key}.1', f'{res}.1'))
                self._add(origin, (f'{key}.2', 'GND' if low else 'VCC'))
                self._add(origin, (f'{res}.2', 'VCC' if low else 'GND'))
            else:
                led, res = f'LED{i+1}', f'R{i+1}'
                if low:
                    self._add(origin, (io, f'{led}.K'))
                    self._add(origin, (f'{led}.A', f'{res}.1'))
                    self._add(origin, (f'{res}.2', 'VCC'))
                else:
                    self._add(origin, (io, f'{res}.1'))
                    self._add(origin, (f'{res}.2', f'{led}.A'))
                    self._add(origin, (f'{led}.K', 'GND'))

    def pin(self, name):
        if isinstance(name, str):
            ep = canonical_pin(self.manifest, name)
            pin = self.pins.get(ep) or self.aliases.get(ep)
            if pin and pin.name not in self.fixed:
                return pin
        raise ValueError(f'没有唯一可采样的 GPIO {name!r}')

    def describe(self):
        if not self.profile:
            return None
        return {'profile': self.profile['id'], 'profileDigest': fingerprint(self.profile),
                'ports': self.ports, 'physicalPins': {k: p.number for k, p in self.pins.items()},
                'aliases': {k: p.name for k, p in self.aliases.items() if k != p.name},
                'uses': self.uses, 'released': self.initial, 'fixed': sorted(self.fixed)}

    def verify(self, doc):
        """按端点集合比较，不以端口位置、绘制顺序或某个电源符号位号推断接线。"""
        parts = doc['components']
        nets = {n['id']: n for n in doc['nets']}
        index = {}
        for ref, part in parts.items():
            for name, pin in part['pins'].items():
                index[f'{ref}.{name}'] = pin

        def physical(ep):
            if ep in index:
                return ep
            ref, name = ep.split('.', 1)
            pins = parts[ref]['pins']
            clean = name.upper().lstrip('/~').replace('$', '')
            found = [key for key, p in pins.items() if key.upper().lstrip('/~').replace('$', '') == clean
                     or p['number'] == name or canonical_pin(self.manifest, f'{ref}.{key}') == ep]
            if len(found) != 1:
                raise ValueError(f'未能匹配唯一物理脚 {ep}')
            return f'{ref}.{found[0]}'

        if self.profile:
            mcu = self.manifest['mcu']
            part = parts[mcu['ref']]
            arm = is_arm(self.manifest)
            if (part['device'] != self.profile['device'] or part['origin'] != '/mcu'
                    or (not arm and part['properties'].get('CLOCK') != str(mcu['clockHz']))
                    or part['properties'].get('PROGRAM') != mcu['firmware'].split('/')[-1]):
                raise ValueError('/mcu: 快照的器件、时钟或固件文件名不符')
            if arm:
                board = part['device'] == 'BLUEPILL'
                hse = mcu.get('clockSource', 'HSI') == 'HSE'
                props = part['properties']
                f401 = self.profile['architecture'] == 'cortex-m4'
                if (props.get('PACKAGE', '') != self.profile['package'] or
                        props.get('CLOCK_SCALE') != (None if f401 else 'Off') or props.get('OSC') != oscillator(mcu)):
                    raise ValueError('/mcu: 封装或外部时钟属性不符')
            connected = {ep for n in self.nets for ep in n.pins}
            for ep, pin in self.pins.items():
                entry = index[physical(ep)]
                if (entry['number'] != str(pin.number) or (not arm and entry['type'] != 'BIDIR')
                        or entry['hidden'] or entry['use'] != self.uses.get(ep)):
                    raise ValueError(f'{ep} 物理脚号、类型或端口用途不符')
                system = arm and not board and (ep.endswith('.PB.2') or hse and ep.endswith(
                    ('.PH.0', '.PH.1') if f401 else ('.PD.0', '.PD.1')))
                if not system and ep not in connected and len(nets[entry['net']]['pins']) != 1:
                    raise ValueError(f'{ep} 存在未声明连接')
            for name, number in self.profile['systemPins'].items():
                if part['pins'][name]['number'] != str(number).split('/')[0]:
                    raise ValueError(f'/mcu: {name} 物理脚号不符')
                if '/' in str(number) and part['pins'][name].get('numbers') != str(number).split('/'):
                    raise ValueError(f'/mcu: {name} 同名供电脚号不全')
                if name in ('VCC', 'GND') and not part['pins'][name]['hidden']:
                    raise ValueError(f'/mcu: {name} 隐藏电源脚不符')
            supplies = [('VCC', 'VCC'), ('GND', 'GND'), ('$EA$', 'VCC'), ('RST', 'GND')]
            if arm:
                supplies = supply_pins(self.profile).items()
            for name, rail in supplies:
                if nets[part['pins'][name]['net']]['supply'] != rail:
                    raise ValueError(f'/mcu: {name} 应接 {rail}')
        for i, comp in enumerate(self.manifest.get('components', [])):
            part = parts[comp['ref']]
            if part['origin'] != f'/components/{i}' or part['part'] != comp.get('part', 'A'):
                raise ValueError(f'/components/{i}: 位号来源或单元不符')
            props = {k.upper(): v for k, v in comp.get('properties', {}).items()}
            if 'value' in comp:
                props['VALUE'] = comp['value']
            if part['device'].upper() != comp['device'].upper() or part['properties'] != props:
                raise ValueError(f'/components/{i}: 器件或属性与声明不符')
        for group in self.nets:
            ends = {physical(ep) for ep in group.pins if ep != group.supply}
            ids = {index[ep]['net'] for ep in ends}
            if len(ids) == 1:
                net = nets[next(iter(ids))]
                if group.name and not group.supply and net.get('name') != group.name:
                    raise ValueError(f'{group.origin}: 网络名与声明不符')
                if net['supply'] == group.supply and (group.supply or set(net['pins']) == ends):
                    continue
            raise ValueError(f'{group.origin}: 网络端点与声明不符 {sorted(ends)}')
