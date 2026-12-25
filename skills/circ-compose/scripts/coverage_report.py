"""Input connectivity, bit transitions and declared control cases for one circuit."""

from models import fields, integer


def _connectivity(path, circuit):
    from logisim import io, netlist

    project = io.load(path)
    target = project.circuit(circuit)
    nets = netlist.extract(project, target)
    unused = []
    for net in nets.nets:
        # Tunnels join a net but do not consume it. A splitter is bidirectional.
        if any(p.port.dir == 'in' or (p.port.dir == 'inout' and target.components[p.comp].name != 'Tunnel')
               for p in net.ports):
            continue
        for ref in net.ports:
            comp = target.components[ref.comp]
            if ref.port.dir == 'out' and comp.name == 'Pin' and project.lib_desc(comp) == '#Wiring':
                unused.append(comp.label)
    return {'unconnectedInputs': sorted(unused),
            'inputConnectivity': 'unchecked' if nets.unknown else 'measured'}


def _goals(goals, inputs, outputs):
    fields(goals, [], ['branches', 'fixedInputs'])
    branches = goals.get('branches', {})
    fixed = goals.get('fixedInputs', {})
    if not isinstance(branches, dict) or not isinstance(fixed, dict):
        raise ValueError('branches and fixedInputs must be objects')
    for pin, spec in fixed.items():
        if pin not in inputs:
            raise ValueError(f'fixedInputs: unknown input {pin!r}')
        fields(spec, ['value', 'reason'])
        integer(spec, 'value', 0, (1 << inputs[pin]) - 1)
        if not isinstance(spec['reason'], str) or not spec['reason'].strip():
            raise ValueError(f'fixedInputs.{pin}: expected a nonempty reason')
    for name, spec in branches.items():
        if not name.strip():
            raise ValueError('expected a nonempty branch name')
        fields(spec, ['when'], ['outputs'])
        when = spec['when']
        if not isinstance(when, dict) or not when:
            raise ValueError(f'branch {name}: expected a nonempty when object')
        for pin in when:
            if pin not in inputs:
                raise ValueError(f'branch {name}: unknown input {pin!r}')
            integer(when, pin, 0, (1 << inputs[pin]) - 1)
        if 'outputs' in spec:
            names = spec['outputs']
            if (not isinstance(names, list) or not names
                    or any(not isinstance(key, str) or key not in outputs for key in names)
                    or len(set(names)) != len(names)):
                raise ValueError(f'branch {name}: expected distinct output pins from {sorted(outputs)}')
    return branches, fixed


def analyze(path, circuit, steps, pins, goals=None):
    """Analyze validated vectors. A branch hit records an assertion, independent of its result."""
    inputs = {name: width for name, direction, width in pins if direction == 'in'}
    outputs = {name for name, direction, _ in pins if direction == 'out'}
    branches, fixed = _goals({} if goals is None else goals, inputs, outputs)
    hits = dict.fromkeys(branches, 0)
    changed = dict.fromkeys(inputs, 0)
    for index, row in enumerate(steps or [], 1):
        values = row['in']
        for pin, spec in fixed.items():
            if values[pin] != spec['value']:
                raise ValueError(f'step {index}: fixedInputs.{pin} expected {spec["value"]}, got {values[pin]}')
        for pin in inputs:
            changed[pin] |= values[pin] ^ steps[0]['in'][pin]
        if not row.get('expect'):
            continue
        for name, spec in branches.items():
            if (all(values[k] == v for k, v in spec['when'].items())
                    and all(k in row['expect'] for k in spec.get('outputs', []))):
                hits[name] += 1

    untoggled = {}
    if steps:
        for pin, width in inputs.items():
            bits = [bit for bit in range(width) if not changed[pin] & (1 << bit)]
            if bits:
                untoggled[pin] = bits
    return {**_connectivity(path, circuit), 'untoggledBits': untoggled, 'fixedInputs': fixed,
            'branchHits': hits, 'uncoveredBranches': sorted(k for k, n in hits.items() if n == 0)}
