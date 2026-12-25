"""Compare native lint results and dispatch general or four-bank RAM layouts."""

from collections import Counter, defaultdict
import re


STRATEGIES = ['layered', 'array', 'datapath', 'hierarchical']


def general_strategies():
    return ('layered', 'flow', 'rows')


def apply_general(path, name):
    """Keep the baseline byte-for-byte or relayout a staged project in place."""
    if name not in general_strategies():
        raise ValueError(f'unknown general layout strategy: {name}')
    if name != 'layered':
        from relayout import redraw
        redraw(path, name)


def _counts(findings):
    warnings = [f for f in findings if f.severity == 'warning']
    unique = {(f.circuit, f.code, f.at, f.message): f for f in warnings}
    # The toolkit emits one summary per circuit, only above its configured limit.
    crossings = sum(int(m[1]) for f in unique.values() if f.code == 'crossings'
                    if (m := re.match(r'(\d+) wire crossings\b', f.message)))
    return dict(raw=dict(Counter(f.code for f in warnings)),
                unique=dict(Counter(f.code for f in unique.values())),
                errors=sum(f.severity == 'error' for f in findings), crossings=crossings)


def metrics(findings):
    findings = list(findings)
    by_circuit = defaultdict(list)
    for issue in findings:
        by_circuit[issue.circuit].append(issue)
    return dict(_counts(findings), byCircuit={k: _counts(v) for k, v in by_circuit.items()})


def score(metrics):
    counts = metrics['unique']
    obscured = sum(counts.get(code, 0) for code in
                   ('label-overlap', 'wire-through-component', 'overlap'))
    return (metrics['errors'], obscured, metrics['crossings'], sum(counts.values()),
            sum(metrics['raw'].values()))


def _wire(circuit, *points):
    for a, b in zip(points, points[1:]):
        circuit.add_wire(a, b)


def _pin(circuit, label, x, y, facing='east'):
    pin, = circuit.find('Pin', label)
    pin.loc = (x, y)
    pin.set('facing', facing)
    pin.set('labelloc', 'south' if facing == 'north' else 'west')
    return pin.loc


def _bank(bank, port):
    bank.wires.clear()
    gate, = bank.find('AND Gate')
    high, = bank.find('Constant')
    split, join = bank.find('Splitter')
    chips = bank.find('RAM')
    # Input order (y, x) determines the automatic pin order on every Bank symbol.
    gate.loc = (260, 90)
    for i, label in enumerate(('CS', 'WE')):
        _wire(bank, _pin(bank, label, 160, 70 + 40 * i), port(gate, f'in{i}'))
    clock = _pin(bank, 'clk', 160, 150)
    addr = _pin(bank, 'Addr', 160, 190)
    high.loc = (420, 360)
    high.set('facing', 'west')
    split.loc = (200, 360)
    _wire(bank, _pin(bank, 'Data', 160, split.loc[1]), split.loc)
    for i, chip in enumerate(chips):
        chip.loc = (420, 180 + 210 * i)
    join.loc = (port(chips[0], 'p1')[0] + 80, split.loc[1])
    qx = join.loc[0] + 70
    _wire(bank, join.loc, (qx, join.loc[1]), _pin(bank, 'Q', qx, join.loc[1] + 50, 'north'))
    for name, source, x in [('p0', addr, 290), ('p4', gate.loc, 350),
                            ('p3', high.loc, 380), ('p5', clock, 320)]:
        taps = [port(chip, name) for chip in chips]
        _wire(bank, source, (x, source[1]))
        _wire(bank, (x, min(source[1], taps[0][1])), (x, taps[-1][1]))
        for tap in taps:
            _wire(bank, (x, tap[1]), tap)
    for i, chip in enumerate(chips):
        for splitter, name, bend in [(split, 'p2', 260), (join, 'p1', join.loc[0] - 50)]:
            src, dst = port(splitter, f's{i}'), port(chip, name)
            _wire(bank, src, (bend, src[1]), (bend, dst[1]), dst)


def _memory(top, port, strategy):
    top.wires.clear()
    inv, = top.find('NOT Gate')
    read, *gates = top.find('AND Gate')
    split, = top.find('Splitter')
    decoder, = top.find('Decoder')
    units = top.find('Bank')
    buffers = top.find('Controlled Buffer')
    tunnels = top.find('Tunnel')
    inv.loc, read.loc = (250, 80), (340, 60)
    _wire(top, _pin(top, 'OE', 150, 40), port(read, 'in0'))
    _wire(top, _pin(top, 'WE', 150, 80), port(inv, 'in'))
    _wire(top, inv.loc, port(read, 'in1'))
    _wire(top, (190, 80), (190, 120))
    split.loc = (220, 210)
    _wire(top, _pin(top, 'A', 150, 210), split.loc)
    sources = {'WE': (190, 120), 'clk': _pin(top, 'clk', 150, 160),
               'Addr': port(split, 's0'), 'Data': _pin(top, 'Din', 150, 280)}

    # Each column shares a set of parallel rails. Distribute selects from above
    # the array, or from the middle of the stack beside the Bank instances.
    central = strategy == 'hierarchical'
    columns = 2 if strategy == 'array' else 1
    rows = len(units) // columns
    pitch = 220
    first_y = 330 if central else 510
    first_x = 610 if central else 730
    decoder.loc = (270, first_y + pitch + 100 if central else 360)
    select = port(split, 's1')
    below = decoder.loc[1] + 40
    _wire(top, select, (select[0], below), (decoder.loc[0], below), decoder.loc)
    for col in range(columns):
        x = first_x + col * 660
        taps = defaultdict(list)
        for row in range(rows):
            i = col * rows + row
            y = first_y + row * pitch
            unit, gate, buf, tunnel = units[i], gates[i], buffers[i], tunnels[i]
            unit.loc, gate.loc, buf.loc = (x, y), (x + 120, y - 70), (x + 160, y)
            buf.set('control', 'left')
            _wire(top, port(unit, 'Q'), port(buf, 'in'))
            ctrl = port(buf, 'ctrl')
            _wire(top, gate.loc, (ctrl[0], gate.loc[1]), ctrl)
            output = col == columns - 1 and row == 0
            tunnel.set('facing', 'west')
            tunnel.loc = (x + 250, y + (70 if output else 0))
            _wire(top, buf.loc, (tunnel.loc[0], y), tunnel.loc)
            if output:
                # Preserve the direct horizontal link expected by merge_pins.check.
                _wire(top, tunnel.loc, _pin(top, 'Dout', x + 190, tunnel.loc[1]))
            for name in sources:
                taps[name].append(port(unit, name))
            taps['read'].append(port(gate, 'in1'))

            cs = port(decoder, f'out{i}')
            gate_in = port(gate, 'in0')
            branch = x - 130
            bend = 310 + 20 * min(i, 3 - i)
            if central:
                _wire(top, cs, (bend, cs[1]), (bend, y), port(unit, 'CS'))
                _wire(top, (branch, y), (branch, gate_in[1]), gate_in)
            else:
                line = (300, 320, 360, 380)[i]
                drop = branch - 30 * row
                _wire(top, cs, (bend, cs[1]), (bend, line), (drop, line),
                      (drop, gate_in[1]), gate_in)
                _wire(top, (branch, gate_in[1]), (branch, y), port(unit, 'CS'))

        for index, (name, source) in enumerate([*sources.items(), ('read', read.loc)]):
            rail = x + 30 if name == 'read' else x - 160 - 30 * (index + (0 if central else rows))
            if col == columns - 1:
                _wire(top, source, (rail, source[1]))
            _wire(top, (rail, source[1]), (rail, taps[name][-1][1]))
            for tap in taps[name]:
                _wire(top, (rail, tap[1]), tap)


def apply(path, strategy):
    """Modify only a staged models.build result, after checking port connectivity."""
    if strategy not in STRATEGIES:
        raise ValueError(f'unknown layout strategy: {strategy}')
    if strategy == 'layered':
        return
    from logisim import geometry, io, netlist

    project = io.load(path)
    if (project.main != 'Memory' or set(project.circuit_names()) != {'Memory', 'Bank'}
            or len(project.circuit('Memory').find('Bank')) != 4
            or len(project.circuit('Bank').find('RAM')) != 2):
        raise ValueError('layout requires four banks with two RAM lanes each')

    def connections(circuit):
        nets = netlist.extract(project, circuit)
        if nets.unknown:
            raise ValueError(f'unknown port geometry in {circuit.name}')
        return {frozenset((p.comp, p.port.name) for p in n.ports) for n in nets.nets if n.ports}

    def port(component, name):
        return geometry.port(project, component, name).pos

    before = [connections(c) for c in project.circuits]
    _bank(project.circuit('Bank'), port)
    _memory(project.circuit('Memory'), port, strategy)
    for circuit, expected in zip(project.circuits, before):
        if connections(circuit) != expected:
            raise ValueError(f'{strategy} changed port connectivity in {circuit.name}')
    io.save(project, path, overwrite=True, backup=False)
