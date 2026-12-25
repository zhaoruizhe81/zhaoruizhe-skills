"""Compute replayable expectations from the design, independently of Logisim."""

import re

from models import validate


_ALIASES = {'and': '&', 'or': '|', 'xor': '^', 'not': '~', 'true': '1', 'false': '0',
            '*': '&', '.': '&', '+': '|', '!': '~'}
_PRECEDENCE = {'(': 0, '|': 1, '^': 2, '&': 3, '~': 4}


def _postfix(text, inputs):
    """Convert a Boolean expression to postfix, without executing user text."""
    result, operators = [], []
    need_operand = True

    def binary(op):
        while operators and _PRECEDENCE[operators[-1]] >= _PRECEDENCE[op]:
            result.append(operators.pop())
        operators.append(op)

    for raw in re.findall(r'[A-Za-z_][A-Za-z0-9_]*|[0-9]+|\S', text):
        token = _ALIASES.get(raw.lower(), raw)
        if token == '~':
            if not need_operand:
                raise ValueError(f'missing operator before {raw!r}')
            operators.append(token)
        elif token in ('&', '|', '^', ')', "'"):
            if need_operand:
                raise ValueError(f'expected operand before {raw!r}')
            if token == "'":
                result.append('~')
            elif token == ')':
                while operators and operators[-1] != '(':
                    result.append(operators.pop())
                if not operators:
                    raise ValueError('unmatched closing parenthesis')
                operators.pop()
            else:
                binary(token)
                need_operand = True
        else:
            if not need_operand:
                binary('&')  # Adjacent operands, e.g. A(B+C), imply AND.
            if token == '(':
                operators.append(token)
                need_operand = True
            elif token in ('0', '1') or token in inputs:
                result.append(token)
                need_operand = False
            else:
                raise ValueError(f'unknown input or invalid token {raw!r}')
    if need_operand:
        raise ValueError('expected operand at end of expression')
    if '(' in operators:
        raise ValueError('missing closing parenthesis')
    return result + operators[::-1]


def check_expressions(design):
    """Validate syntax and references only, even above the enumeration limit."""
    inputs = set(design['inputs'])
    for name, text in design['outputs'].items():
        try:
            _postfix(text, inputs)
        except ValueError as exc:
            raise ValueError(f'logic output {name}: {exc}') from exc


def _evaluate(tokens, values):
    stack = []
    for token in tokens:
        if token == '~':
            stack[-1] ^= 1
        elif token in ('&', '|', '^'):
            right = stack.pop()
            if token == '&':
                stack[-1] &= right
            elif token == '|':
                stack[-1] |= right
            else:
                stack[-1] ^= right
        else:
            stack.append(int(token) if token in ('0', '1') else values[token])
    return stack[0]


def _logic(design):
    inputs, outputs = design['inputs'], design['outputs']
    if len(inputs) > 10:
        raise ValueError('logic testgen supports at most 10 inputs')
    size = 1 << len(inputs)
    if size * len(outputs) > 65536:
        raise ValueError('logic testgen supports at most 65536 assertions')
    programs = {key: _postfix(text, inputs) for key, text in outputs.items()}
    rows = []
    for index in range(size):
        values = {pin: (index >> (len(inputs) - 1 - i)) & 1 for i, pin in enumerate(inputs)}
        expect = {pin: _evaluate(program, values) for pin, program in programs.items()}
        rows.append({'in': values, 'expect': expect})
    return rows


def _adder(width):
    size = 1 << width
    if width <= 4:
        pairs = ((a, b) for a in range(size) for b in range(size))
    else:
        # Generate a carry at each bit and propagate it through runs of ones.
        pairs = {(size - 1, size - 1), (0, 0)}
        for i in range(width):
            bit = 1 << i
            ones = (bit << 1) - 1
            pairs.update(((bit, bit), (ones, 0), (0, ones), (ones, 1), (1, ones)))
        pairs = sorted(pairs)
    rows = []
    for a, b in pairs:
        for cin in (0, 1):
            carry, low = divmod(a + b + cin, size)
            rows.append({'in': {'A': a, 'B': b, 'Cin': cin}, 'expect': {'S': low, 'Cout': carry}})
    return rows


def _counter(width):
    size = 1 << width
    rows = []
    q = None
    # Check clear with enable from both 1 and 0, even for a one-bit counter.
    cycles = [(0, 1), (1, 0), (0, 0), (1, 1), (1, 1)]
    cycles.extend([(1, 0)] * min(size, 256))
    for en, clr in cycles:
        setup = {'in': {'clk': 0, 'en': en, 'clr': clr}}
        if q is not None:
            setup['expect'] = {'Q': q}
        rows.append(setup)
        q = 0 if clr else (q + en) % size
        rows.append({'in': {'clk': 1, 'en': en, 'clr': clr}, 'expect': {'Q': q}})
    return rows


def _ram(design):
    bits, banks = design['addressBits'], design['banks']
    width = design['chipWidth'] * design['lanes']
    mask, disabled = (1 << width) - 1, 'U' * width
    rows = []

    def write(addr, data, oe):
        for clk in (0, 1):
            rows.append({'in': {'A': addr, 'Din': data, 'WE': 1, 'OE': oe, 'clk': clk},
                         'expect': {'Dout': disabled}})

    def read(addr, data, oe=1):
        rows.append({'in': {'A': addr, 'Din': data ^ mask, 'WE': 0, 'OE': oe, 'clk': 0},
                     'expect': {'Dout': data if oe else disabled}})

    # Write all probes before reading any. Distinct multi-pass signatures expose
    # address aliases even if a word is too narrow to hold a probe number.
    offsets = [0, *(1 << i for i in range(bits)), (1 << bits) - 1]
    addresses = [(bank << bits) + offset for bank in range(banks) for offset in offsets]
    for shift in range(0, (len(addresses) - 1).bit_length(), width):
        probes = [(addr, mask ^ ((index >> shift) & mask)) for index, addr in enumerate(addresses)]
        for addr, data in probes:
            write(addr, data, 0)
        for addr, data in probes:
            read(addr, data)

    for bank in range(banks):
        addr = bank << bits
        for i in range(width):
            for data in (1 << i, mask ^ (1 << i)):
                write(addr, data, 1)
                read(addr, data)
        read(addr, data, 0)
    return rows


def generate(design):
    """Return a bounded list of complete input rows for circq verify --steps."""
    if not isinstance(design, dict) or design.get('kind') not in ('logic', 'adder', 'counter', 'ram'):
        raise ValueError('testgen requires a logic, adder, counter or ram design')
    validate(design)
    kind = design['kind']
    if kind == 'logic':
        return _logic(design)
    if kind == 'adder':
        return _adder(design['width'])
    if kind == 'counter':
        return _counter(design['width'])
    return _ram(design)
