"""Resolve targets against one complete extraction, without renaming physical rails."""

from collections import Counter, defaultdict
from pathlib import PureWindowsPath

from .instruments import _parse_sdf, require


class Targets:
    def __init__(self, extracted):
        require(extracted.get('complete') and extracted.get('nets'), '需要完整的工程网络回读')
        self.nets = {n['id']: n for n in extracted['nets']}
        self.names = defaultdict(set)
        self.pins = defaultdict(set)
        self.visible = defaultdict(list)
        bindings = extracted['power']['bindings']
        self.hidden_rails = {rail for label, rail in [('VDD', 'VCC/VDD'), ('GND', 'GND')]
                             if bindings.get(label) == rail}
        for net_id, net in self.nets.items():
            self.names[net_id.casefold()].add(net_id)
            if net['rail']:
                for name in (net['rail'], '@RAIL.' + net['rail']):
                    self.names[name.casefold()].add(net_id)
        for row in extracted['components'] + extracted['generators'] + extracted['terminals']:
            for pin in row['pins']:
                ep = row['ref'], pin['name']
                names = ['.'.join(ep)]
                if row['kind'] == 'terminal':
                    names.append(row['ref'])
                if pin['role'] == 'visible':
                    self.visible[pin['net']].append(ep)
                for name in names:
                    self.names[name.casefold()].add(pin['net'])
                    if pin['role'] == 'visible':
                        self.pins[name.casefold()].add(ep)

    def net(self, text):
        require(isinstance(text, str) and text.strip(), '网络目标须为非空字符串')
        ids = self.names.get(text.strip().casefold())
        require(ids, f'工程中不存在目标 {text!r}')
        require(len(ids) == 1, f'网络目标有歧义 {text!r}')
        return self.nets[next(iter(ids))]

    def endpoint(self, text):
        net = self.net(text)
        exact = self.pins.get(text.strip().casefold())
        if exact:
            require(len(exact) == 1, f'引脚有歧义 {text!r}')
            return next(iter(exact))
        candidates = self.visible[net['id']]
        if not candidates and net['rail'] in self.hidden_rails:
            return '@RAIL', net['rail']
        require(candidates, f'{text!r} 所在网络 {net["id"]} 无可见引脚或端子')
        return candidates[0]


def check_sdf(path, design, extracted):
    title, parts, nets = _parse_sdf(path)
    require(PureWindowsPath(title).name.casefold() == str(design).casefold(),
            f'SDF Design 不符 {title!r} / {design!r}')
    require(extracted.get('complete'), '需要完整的工程回读')
    expected = {d['ref']: d['device'] for d in extracted['components']}
    require(expected == {ref: p[0] for ref, p in parts.items()}, 'SDF 器件位号或型号与工程不符')
    expected_nets = Counter((n['rail'], tuple(sorted(n['pins']))) for n in extracted['nets'])
    actual = Counter()
    for name, entries in nets.items():
        rail = name if any(kind == 'PR' for _, kind, _ in entries) else None
        pins = tuple(sorted(f'{ref}.{pin}' for ref, _, pin in entries if pin))
        actual[rail, pins] += 1
    require(expected_nets == actual, f'SDF 网络与工程不符，缺少 {(expected_nets-actual).total()} 网，'
                                     f'多出 {(actual-expected_nets).total()} 网')
