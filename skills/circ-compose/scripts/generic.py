"""Validate a declarative netlist, then lower its checked connections to the builder."""

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
import json
from pathlib import Path
import re


REGISTRY = json.loads((Path(__file__).resolve().parents[1] / 'schemas' /
                       'ports-3.9.0.json').read_text(encoding='utf-8'))
COMPONENTS = REGISTRY['components']
NAME = r'[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*'
REFERENCE = re.compile(rf'({NAME}(?:\.{NAME})?)(?:\[([0-9]+)(?::([0-9]+))?\])?')


def _object(value, path, required=None, optional=()):
    if not isinstance(value, dict):
        raise ValueError(f'{path}: expected an object')
    if required is None:
        return value
    missing = set(required) - value.keys()
    extra = value.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f'{path}: missing fields {sorted(missing)}, unknown fields {sorted(extra)}')
    return value


def _name(value, path):
    if not isinstance(value, str) or not re.fullmatch(NAME, value):
        raise ValueError(f'{path}: invalid name {value!r}')
    return value


def _number(value, path, low=1, high=64):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{path}: expected integer {low}..{high}, got {value!r}')
    return value


def _ordered(graph, message, expand=None):
    try:
        return list(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        cycle = exc.args[1]
        if expand is not None:
            cycle = expand(cycle)
        raise ValueError(f'{message}: {" -> ".join(cycle)}') from None


@dataclass(frozen=True)
class Signal:
    # Aliases/slices resolve to an input, output port or shared bus. Integers are literals.
    source: str | int
    low: int
    width: int


@dataclass
class Instance:
    spec: dict
    inputs: dict
    outputs: dict
    attrs: dict
    connections: dict


def _instance(spec, path, interfaces):
    key = 'circuit' if 'circuit' in spec else 'type'
    kind = _name(spec.get(key), f'{path}.{key}')
    required = ['id', key, 'in']
    if key == 'circuit':
        _object(spec, path, required, ['repeat'])
        if kind not in interfaces:
            raise ValueError(f'{path}: unknown circuit {kind!r}')
        return Instance(spec, *interfaces[kind], {}, {})
    if kind not in COMPONENTS:
        raise ValueError(f'{path}: unknown component type {kind!r}')
    import catalog
    if kind in catalog.EXTRA:
        return catalog.extra_instance(spec, path)
    entry = COMPONENTS[kind]
    attrs = dict(entry.get('attrs', {}))
    params = {}
    allowed = ['repeat']
    count = 1
    parts = []
    if kind in ('Splitter', 'Merge'):
        parts = spec.get('widths')
        if not isinstance(parts, list) or not 2 <= len(parts) <= 64:
            raise ValueError(f'{path}.widths: expected 2..64 widths')
        count = len(parts)
        total = sum(_number(w, f'{path}.widths[{i}]') for i, w in enumerate(parts))
        params['total'] = _number(total, f'{path}.total')
        allowed.append('widths')
    else:
        allowed.append('width')
        width = _number(spec.get('width', 1), f'{path}.width')
        params['width'] = width
        if kind == 'RAM':
            allowed.append('addressBits')
            bits = _number(spec.get('addressBits'), f'{path}.addressBits', 2, 16)
            params['addressBits'] = bits
            attrs.update(addrWidth=bits, dataWidth=width)
        else:
            attrs['width'] = width
        if 'in{i}' in entry['inputs']:
            allowed.append('inputs')
            count = _number(spec.get('inputs', 2), f'{path}.inputs', 2, 32)
            if kind == 'MUX':
                if count & (count - 1):
                    raise ValueError(f'{path}.inputs: MUX needs a power of two')
                params['select'] = count.bit_length() - 1
                attrs.update(select=params['select'], enable='false')
            else:
                attrs['inputs'] = count
                if count > 5:
                    attrs['size'] = 70
    _object(spec, path, required, allowed)

    def ports(direction):
        result = {}
        for port, width in entry[direction].items():
            for i in range(count if '{i}' in port else 1):
                result[port.format(i=i)] = parts[i] if width == 'part' else params.get(width, width)
        return result

    return Instance(spec, ports('inputs'), ports('outputs'), attrs, {})


def _instances(body, name, interfaces):
    result = {}
    seen = set()
    if not isinstance(body['instances'], list):
        raise ValueError(f'{name}.instances: expected an array')
    for index, raw in enumerate(body['instances']):
        path = f'{name}.instances[{index}]'
        _object(raw, path)
        if not isinstance(raw.get('id'), str):
            raise ValueError(f'{path}: expected instance id')
        inputs = _object(raw.get('in'), f'{path}.in')
        count = _number(raw.get('repeat', 1), f'{path}.repeat', 1, 256)
        for i in range(count):
            def expand(value):
                return value.replace('{i}', str(i)) if 'repeat' in raw and isinstance(value, str) else value

            label = _name(expand(raw['id']), f'{path}.id')
            if label.lower() in seen:
                raise ValueError(f'{path}: duplicate instance {label!r}')
            seen.add(label.lower())
            spec = {**raw, 'id': label, 'in': {k: expand(v) for k, v in inputs.items()}}
            result[label] = _instance(spec, f'{name}.{label}', interfaces)
    return result


def _buses(name, nets, cells, signals):
    buses = {}
    owners = {}
    for net, spec in nets.items():
        if not isinstance(spec, dict):
            continue
        path = f'{name}.nets.{net}'
        drivers = _object(spec, path, ['drivers'])['drivers']
        if not isinstance(drivers, list) or len(drivers) < 2:
            raise ValueError(f'{path}.drivers: expected at least two drivers')
        width = None
        for i, ref in enumerate(drivers):
            where = f'{path}.drivers[{i}]'
            if not isinstance(ref, str) or '.' not in ref or ref not in signals:
                raise ValueError(f'{where}: expected a whole local output port, got {ref!r}')
            label, port = ref.split('.')
            if port != 'out' or cells[label].spec.get('type') not in ('TriState', 'TriStateNot'):
                raise ValueError(f'{where}: {ref} must be TriState.out or TriStateNot.out')
            if ref in owners:
                raise ValueError(f'{where}: duplicate driver {ref} already on {owners[ref]}')
            owners[ref] = net
            if width is not None and signals[ref].width != width:
                raise ValueError(f'{where}: width mismatch, expected {width}, got {signals[ref].width}')
            width = signals[ref].width
        buses[net] = drivers
        # Once joined, even a direct reference to one terminal reads the resolved bus.
        signals[net] = Signal(net, 0, width)
        for ref in drivers:
            signals[ref] = signals[net]
    return buses


def _connections(name, body, interface, cells):
    inputs, outputs = interface
    nets = _object(body.get('nets', {}), f'{name}.nets')
    signals = {pin: Signal(pin, 0, width) for pin, width in inputs.items()}
    for label, cell in cells.items():
        for port, width in cell.outputs.items():
            source = f'{label}.{port}'
            signals[source] = Signal(source, 0, width)

    def parse(value, path):
        match = REFERENCE.fullmatch(value) if isinstance(value, str) else None
        if not match:
            raise ValueError(f'{path}: invalid signal or slice {value!r}')
        return match.groups()

    def resolve(value, path, width=None):
        if type(value) is int and width is not None:
            return Signal(_number(value, path, 0, (1 << width) - 1), 0, width)
        source, hi, lo = parse(value, path)
        if source not in signals:
            error = 'unknown output port' if '.' in source else 'unknown signal'
            raise ValueError(f'{path}: {error} {source!r}')
        signal = signals[source]
        if hi is not None:
            high, low = int(hi), int(lo or hi)
            if not 0 <= low <= high < signal.width:
                raise ValueError(f'{path}: slice {value!r} outside width {signal.width} or reversed')
            signal = Signal(signal.source, signal.low + low, high - low + 1)
        if width is not None and signal.width != width:
            raise ValueError(f'{path}: width mismatch, expected {width}, got {signal.width} from {value}')
        return signal

    aliases = {}
    for net, value in nets.items():
        _name(net, f'{name}.nets')
        if net in inputs or net in outputs:
            raise ValueError(f'{name}: net {net!r} conflicts with a pin')
        if isinstance(value, dict):
            continue
        parent = parse(value, f'{name}.nets.{net}')[0]
        aliases[net] = [parent] if parent in nets and isinstance(nets[parent], str) else []
    buses = _buses(name, nets, cells, signals)
    for net in _ordered(aliases, f'{name}: recursive net'):
        signals[net] = resolve(nets[net], f'{name}.nets.{net}')
    for label, cell in cells.items():
        values = cell.spec['in']
        extra = values.keys() - cell.inputs.keys()
        missing = cell.inputs.keys() - values.keys()
        if extra:
            raise ValueError(f'{name}.{label}: unknown input ports {sorted(extra)}')
        if missing:
            raise ValueError(f'{name}.{label}: missing input ports {sorted(missing)}')
        for port, width in cell.inputs.items():
            cell.connections[port] = resolve(values[port], f'{name}.{label}.{port}', width)
    pins = {pin: resolve(body['outputs'][pin]['from'], f'{name}.{pin}', width)
            for pin, width in outputs.items()}
    return {k: signals[k] for k in nets}, pins, buses


@dataclass(frozen=True)
class _Path:
    # Share prefixes and child paths. Only expand the witness for a detected cycle.
    previous: '_Path | None'
    target: str
    pin: str | None
    child: '_Path | None'


def _cycle_ports(cycle, graph):
    yield cycle[0]
    for source, target in zip(cycle, cycle[1:]):
        stack = [('', _Path(None, target, *graph[target][source]))]
        while stack:
            prefix, step = stack.pop()
            if isinstance(step, str):
                yield prefix + step
                continue
            stack.append((prefix, step.target))
            if step.pin is not None:
                inside = prefix + step.target.partition('.')[0] + '.'
                if step.child is not None:
                    stack.append((inside, step.child))
                stack.append((inside, step.pin))
            if step.previous is not None:
                stack.append((prefix, step.previous))


def _dependencies(name, cells, inputs, outputs, buses, summaries):
    """Keep one combinational path per reachable input of each output, bottom up."""
    graph = {bus: dict.fromkeys(drivers, (None, None)) for bus, drivers in buses.items()}
    for label, cell in cells.items():
        kind = cell.spec.get('type')
        for port in cell.outputs:
            child = {}
            if 'circuit' in cell.spec:
                child = summaries[cell.spec['circuit']][port]
                pins = sorted(child)
            elif kind == 'Register':
                pins = ('clr',)
            elif kind == 'RAM':
                pins = ('addr', 'oe')
            elif kind == 'DFlipFlop':
                physical = COMPONENTS[kind].get('ports', {})
                pins = [p for p in cell.inputs if physical.get(p, p) not in ('D', 'clk')]
            else:
                pins = cell.inputs
            edges = {}
            for pin in pins:
                source = cell.connections[pin].source
                if isinstance(source, str):
                    edges.setdefault(source, (pin, child.get(pin)))
            graph[f'{label}.{port}'] = edges

    cones = {pin: {pin: None} for pin in inputs}
    ordered = {}
    internal = {out: [s for s in sources if s not in inputs] for out, sources in graph.items()}
    for target in _ordered(internal, f'{name}: combinational cycle', lambda cycle: _cycle_ports(cycle, graph)):
        paths = {}
        for source, edge in graph[target].items():
            for pin, previous in cones[source].items():
                if pin not in paths:
                    paths[pin] = _Path(previous, target, *edge)
        cones[target] = paths
        if '.' in target:
            label = target.partition('.')[0]
            ordered[label] = cells[label]
    summaries[name] = {pin: cones.get(signal.source, {}) for pin, signal in outputs.items()}
    return ordered


def _plan(design):
    _object(design, 'design', ['kind', 'main', 'circuits'], ['spacing'])
    if design['kind'] != 'circuit' or design.get('spacing', 'roomy') not in ('compact', 'normal', 'roomy'):
        raise ValueError('expected kind circuit and valid spacing')
    bodies = _object(design['circuits'], 'circuits')
    main = _name(design['main'], 'main')
    if main not in bodies:
        raise ValueError(f'unknown main circuit {main!r}')
    interfaces = {}
    for name, body in bodies.items():
        _name(name, 'circuits')
        _object(body, name, ['inputs', 'outputs', 'instances'], ['nets'])
        inputs = _object(body['inputs'], f'{name}.inputs')
        outputs = _object(body['outputs'], f'{name}.outputs')
        if not outputs:
            raise ValueError(f'{name}: expected at least one output')
        if len({p.lower() for p in [*inputs, *outputs]}) != len(inputs) + len(outputs):
            raise ValueError(f'{name}: duplicate pin ignoring case')
        for pin, value in inputs.items():
            _number(value, f'{name}.{_name(pin, name)}')
        for pin, spec in outputs.items():
            path = f'{name}.{_name(pin, name)}'
            _object(spec, path, ['width', 'from'])
            _number(spec['width'], path)
        interfaces[name] = inputs, {p: spec['width'] for p, spec in outputs.items()}
    instances = {name: _instances(body, name, interfaces) for name, body in bodies.items()}
    hierarchy = {name: [c.spec['circuit'] for c in cells.values() if 'circuit' in c.spec]
                 for name, cells in instances.items()}
    summaries = {}
    for name in _ordered(hierarchy, 'recursive circuit reference'):
        cells = instances[name]
        inputs = interfaces[name][0]
        nets, outputs, buses = _connections(name, bodies[name], interfaces[name], cells)
        ordered = _dependencies(name, cells, inputs, outputs, buses, summaries)
        yield name, inputs, ordered, nets, outputs, buses


def validate(design):
    """Return JSON-ready interfaces and counts without importing logisim or running Java."""
    circuits = {}
    for name, inputs, cells, nets, outputs, _ in _plan(design):
        pins = [[pin, 'in', width] for pin, width in inputs.items()]
        pins.extend([pin, 'out', signal.width] for pin, signal in outputs.items())
        circuits[name] = dict(pins=pins, instances=len(cells), nets={k: s.width for k, s in nets.items()})
    main = design['main']
    return dict(kind='circuit', version=REGISTRY['version'], main=main,
                pins=circuits[main]['pins'], circuits=circuits)


def _splitter(circuit, widths, *, bus=None, parts=None):
    # 3.9.0 omits bit1=1 on save. The pinned toolkit instead infers bit1=0 when
    # fanout < incoming. Swap physical branches to keep both mappings explicit.
    swap = widths[0] == 1 and sum(widths) > len(widths)
    if bus is not None:
        parts = circuit.split(bus, widths)
        result = parts
        node = parts[0].node
        if swap:
            parts[0], parts[1] = parts[1], parts[0]
    else:
        if swap:
            parts = [parts[1], parts[0], *parts[2:]]
        result = circuit.merge(parts)
        node = result.node
    if swap:
        node.attrs['bit0'] = '1'
        for i in range(1, 1 + widths[1]):
            node.attrs[f'bit{i}'] = '0'
    return result


def _wire(circuit, inputs, cells, nets, outputs, buses):
    drivers = {pin: circuit.input(pin, width) for pin, width in inputs.items()}
    # All requested slices of a bus share one splitter. Overlaps rejoin adjacent parts.
    cuts = {}
    for connections in [outputs, *(c.connections for c in cells.values())]:
        for signal in connections.values():
            if isinstance(signal.source, str):
                cuts.setdefault(signal.source, set()).update((signal.low, signal.low + signal.width))
    for name in buses:
        if name in cuts:
            drivers[name] = circuit.tap(name, nets[name].width, 'east')
    split = {}
    cache = {}

    def wire(signal):
        if type(signal.source) is int:
            return circuit.const(signal.source, signal.width)
        source = signal.source
        bus = drivers[source]
        if bus.width == signal.width:
            return bus
        if source not in split:
            bounds = sorted(cuts[source] | {0, bus.width})
            widths = [b - a for a, b in zip(bounds, bounds[1:])]
            split[source] = bounds, _splitter(circuit, widths, bus=bus)
        if signal not in cache:
            bounds, parts = split[source]
            group = parts[bounds.index(signal.low):bounds.index(signal.low + signal.width)]
            cache[signal] = group[0] if len(group) == 1 else _splitter(
                circuit, [part.width for part in group], parts=group)
        return cache[signal]

    # Allocate ordinary components before wiring so registers can feed their own data path.
    nodes = {}
    for label, cell in cells.items():
        kind = cell.spec.get('type')
        if kind in ('Splitter', 'Merge'):
            args = [wire(s) for s in cell.connections.values()]
            widths = cell.spec['widths']
            if kind == 'Splitter':
                parts = _splitter(circuit, widths, bus=args[0])
            else:
                parts = [_splitter(circuit, widths, parts=args)]
            for pin, part in zip(cell.outputs, parts):
                drivers[f'{label}.{pin}'] = part
            continue
        if 'circuit' in cell.spec:
            node = circuit.instance(cell.spec['circuit'])
            ports = {}
        else:
            entry = COMPONENTS[cell.spec['type']]
            node = circuit.component(entry['lib'], entry['name'], cell.attrs)
            ports = entry.get('ports', {})
        nodes[label] = node, ports
        for pin in cell.outputs:
            drivers[f'{label}.{pin}'] = node[ports.get(pin, pin)]
    for name, refs in buses.items():
        for ref in refs:
            circuit.connect(drivers[ref], circuit.tap(name, nets[name].width, 'west'))
    for label, (node, ports) in nodes.items():
        for pin, signal in cells[label].connections.items():
            circuit.connect(wire(signal), node[ports.get(pin, pin)])
    for pin, signal in outputs.items():
        circuit.output(pin, wire(signal), signal.width)
    # Routing can introduce tunnels. Logisim clears labels like "splitter" that
    # equal a component name, even on toolkit-generated tunnels.
    for node in circuit.nodes:
        for terminal in node.inputs.values():
            circuit.name_net(terminal, f'net{terminal.node.index}_{terminal.port}')
    for name, signal in nets.items():
        if signal in cache or (signal.source in drivers and signal.width == drivers[signal.source].width):
            circuit.name_net(wire(signal), f'net_{name}')


def project(design):
    """Return an unsaved toolkit Project. Project.save() performs placement and routing."""
    plan = list(_plan(design))
    from logisim.builder import Circuit, Project

    class BusCircuit(Circuit):
        def __init__(self, name, spacing):
            super().__init__(name, spacing=spacing)
            self.bus_labels = {}

        def tap(self, name, width, facing):
            # Keep each branch independent during the router's single-driver checks.
            label = f'tap{len(self.nodes)}_{name}'
            self.bus_labels[label] = f'bus_{name}'
            attrs = dict(label=label, width=width, facing=facing)
            return self.component('#Wiring', 'Tunnel', attrs)['io']

        def to_model(self, project):
            model = super().to_model(project)
            for component in model.components:
                if component.name == 'Tunnel' and component.label in self.bus_labels:
                    component.label = self.bus_labels[component.label]
            return model

    result = Project(main=design['main'])
    for name, *args in plan:
        circuit = result.add(BusCircuit(name, spacing=design.get('spacing', 'roomy')))
        _wire(circuit, *args)
    return result
