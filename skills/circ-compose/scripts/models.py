"""Translate small declarative designs to logisim-toolkit projects."""

from pathlib import Path
import re
import shutil

from merge_pins import merge


def fields(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise ValueError('expected a JSON object')
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f'missing fields: {sorted(missing)}, unknown fields: {sorted(extra)}')


def integer(obj, key, low, high):
    value = obj[key]
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{key} must be an integer in {low}..{high}')
    return value


def _memory_shape(design):
    fields(design, ['kind', 'addressBits', 'chipWidth', 'banks', 'lanes'], ['spacing'])
    bits = integer(design, 'addressBits', 2, 16)
    width = integer(design, 'chipWidth', 1, 32)
    banks = integer(design, 'banks', 1, 4)
    lanes = integer(design, 'lanes', 1, 4)
    if banks not in (1, 2, 4) or width * lanes > 32:
        raise ValueError('banks must be 1, 2 or 4 and chipWidth * lanes <= 32')
    return bits, width, banks, lanes


def memory(design, spacing):
    from logisim.builder import Circuit, Project

    bits, width, banks, lanes = _memory_shape(design)
    word = width * lanes
    cell = Circuit('Bank', spacing=spacing)
    addr, data = cell.input('Addr', bits), cell.input('Data', word)
    select, write, clock = cell.inputs('CS', 'WE', 'clk')
    enable = cell.and_(select, write)
    high = cell.const(1)
    parts = cell.split(data, [width] * lanes) if lanes > 1 else [data]
    outputs = []
    for part in parts:
        # In evolution 3.9.0 bibus means separate buses. p3/p4/p5 are OE/WE/clock.
        chip = cell.component('#Memory', 'RAM', {
            'appearance': 'classic', 'databus': 'bibus', 'asyncread': 'true',
            'addrWidth': bits, 'dataWidth': width,
        }, p0=addr, p2=part, p3=high, p4=enable, p5=clock)
        outputs.append(chip['p1'])
    cell.output('Q', cell.merge(outputs) if lanes > 1 else outputs[0], word)

    top = Circuit('Memory', spacing=spacing)
    project = Project(cell, top, main=top.name)
    sel_bits = banks.bit_length() - 1
    address = top.input('A', bits + sel_bits)
    din = top.input('Din', word)
    we, oe, clk = top.inputs('WE', 'OE', 'clk')
    read = top.and_(oe, top.not_(we))
    if sel_bits:
        address, bank = top.split(address, [bits, sel_bits])
        decoder = top.decoder(bank)
        selects = [decoder[f'out{i}'] for i in range(banks)]
    else:
        selects = [top.const(1)]
    for i, cs in enumerate(selects):
        unit = top.instance(cell, Addr=address, Data=din, CS=cs, WE=we, clk=clk)
        # A separate-bus RAM may hold its old output when disabled. Isolate it explicitly.
        buf = top.component('#Gates', 'Controlled Buffer', {'width': word},
                            **{'in': unit['Q'], 'ctrl': top.and_(cs, read)})
        top.output(f'Dout{i}' if banks > 1 else 'Dout', buf, word)
    return project


def validate(design):
    """Check template parameters and infer the top-level interface before layout."""
    if not isinstance(design, dict) or 'kind' not in design:
        raise ValueError('design.kind is required')
    kind = design['kind']
    if kind == 'circuit':
        import generic
        return generic.validate(design)
    if design.get('spacing', 'roomy') not in ('roomy', 'normal', 'compact'):
        raise ValueError('invalid spacing')
    if kind == 'source':
        fields(design, ['kind', 'file'], ['bus'])
        if not isinstance(design['file'], str) or Path(design['file']).suffix.lower() != '.circ':
            raise ValueError('source must be a .circ file')
        if 'bus' in design:
            bus = design['bus']
            fields(bus, ['circuit', 'prefix', 'count', 'label', 'width'])
            integer(bus, 'width', 1, 64)
            integer(bus, 'count', 2, 256)
            if any(not isinstance(bus[k], str) or not bus[k].strip() for k in ('circuit','prefix','label')):
                raise ValueError('expected nonempty circuit, prefix and label')
        return {'kind': kind, 'file': design['file']}
    if kind == 'logic':
        from guards import check_logic_inputs
        from testgen import check_expressions
        fields(design, ['kind', 'name', 'inputs', 'outputs'], ['spacing'])
        names, expressions = design['inputs'], design['outputs']
        if (not isinstance(names, list) or not names or not isinstance(expressions, dict) or not expressions
                or not all(isinstance(s, str) and s.strip() for s in [*names, *expressions.values()])):
            raise ValueError('logic requires an input list and output expressions')
        if len({n.lower() for n in [*names, *expressions]}) != len(names) + len(expressions):
            raise ValueError('logic pin names must be unique')
        for name in [design['name'], *names, *expressions]:
            if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*', name):
                raise ValueError(f'invalid circuit or pin name: {name!r}')
        check_logic_inputs(names)
        check_expressions(design)
        inputs, outputs = dict.fromkeys(names, 1), dict.fromkeys(expressions, 1)
    elif kind in ('adder', 'counter'):
        fields(design, ['kind', 'width'], ['spacing'])
        width = integer(design, 'width', 1, 32)
        if kind == 'counter':
            inputs, outputs = dict(clk=1, en=1, clr=1), dict(Q=width)
        else:
            inputs, outputs = dict(A=width, B=width, Cin=1), dict(S=width, Cout=1)
    elif kind == 'ram':
        bits, width, banks, lanes = _memory_shape(design)
        inputs = dict(A=bits + banks.bit_length() - 1, Din=width * lanes, WE=1, OE=1, clk=1)
        outputs = dict(Dout=width * lanes)
    else:
        raise ValueError(f'unknown design.kind: {kind}')
    return {'kind': kind, 'pins': [[key, direction, width] for direction, ports in
                                  (('in', inputs), ('out', outputs)) for key, width in ports.items()]}


def build(design, base: Path, path: Path):
    validate(design)
    kind = design['kind']
    spacing = design.get('spacing', 'compact' if kind == 'ram' else 'roomy')
    bus = design.get('bus') if kind == 'source' else None
    if kind == 'source':
        shutil.copyfile(base / design['file'], path)
    else:
        from logisim import generate
        from logisim.builder import Project
        if kind == 'circuit':
            import generic
            project = generic.project(design)
        elif kind == 'logic':
            project = Project(generate.expression_circuit(design['outputs'], inputs=design['inputs'],
                              name=design['name'], spacing=spacing))
        elif kind in ('counter', 'adder'):
            factory = generate.counter if kind == 'counter' else generate.ripple_adder
            project = factory(design['width'], spacing=spacing)
        elif kind == 'ram':
            project = memory(design, spacing)
            if design['banks'] > 1:
                bus = dict(circuit='Memory', prefix='Dout', count=design['banks'],
                           label='DOUT', width=design['chipWidth'] * design['lanes'])
        project.save(path)
    if bus:
        text = merge(path.read_text(encoding='utf-8'), offset=80, **bus)
        path.write_text(text, encoding='utf-8')
