"""Declarative Proteus instruments and strict logical SDF comparison."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re


DC_MODELS = {'dcVoltmeter': 'DCVMETER', 'dcAmmeter': 'DCIMETER'}
LOGIC_INPUTS = {f'A{i}': 'IP' for i in range(16)}
LOGIC_BUSES = {f'B{i}[0..7]': 'PS' for i in range(4)}
LOGIC_SDF = LOGIC_INPUTS | {f'B{i}{bit}': 'PS' for i in range(4) for bit in range(8)}
DEVICES = {
    'virtualTerminal': ('$IVIRTUAL TERMINAL', 'VTERM.DLL', dict(RXD='IP', RTS='OP', TXD='OP', CTS='IP')),
    'oscilloscope': ('$IOSCILLOSCOPE', 'DSO.DLL', dict.fromkeys('ABCD', 'IP')),
    'i2cDebugger': ('$II2C DEBUGGER', 'I2CDEBUG.DLL', dict(SDA='IO', SCL='IO', TRIG='IP')),
    'dcVoltmeter': ('$IDC VOLTMETER', 'READOUT', {'-': 'PS', '+': 'PS'}),
    'dcAmmeter': ('$IDC AMMETER', 'READOUT', {'+': 'PS', '-': 'PS'}),
    'logicAnalyser': ('$ILOGIC ANALYSER', 'DLA', LOGIC_INPUTS | LOGIC_BUSES),
}
MARKERS = {'PR', 'PT', 'GT', 'IT', 'OT'}
PIN_TYPES = {'IO', 'BI', 'IP', 'OP', 'PP', 'PS', 'TS', 'OC', 'OE', 'NC'}
RAILS = {'+3.3V': '3V3', 'VCC/VDD': '3V3', 'VDD': '3V3', '+5V': '5V',
         'VCC': '5V', 'GND': 'GND', 'VSS': 'GND'}
TERMINAL_SETTINGS = {
    'BAUDRATE': range(1, 1_000_001), 'DATABITS': (7, 8), 'PARITY': ('NONE', 'EVEN', 'ODD'),
    'STOPBITS': (1, 2), 'XONXOFF': (0, 1), 'SIGPOL': (0, 1), 'CTLPOL': (0, 1),
}
SCOPE_SETTINGS = {
    'HORIZVAL', 'TRIGAUTO', 'TRIGSRC', 'TRIGEDGE', 'TRIGACDC', 'TRIGLEVEL', 'TRIGDELAY',
    'HORIZSRC', 'HORIZPOS', 'TRIGCURSORS', 'CHASUM', 'CHCSUM',
} | {f'CH{ch}{setting}' for ch in 'ABCD' for setting in ('VAL', 'POS', 'ACDC', 'INV')}
SCOPE_FLAGS = {'TRIGAUTO', 'TRIGCURSORS', 'CHASUM', 'CHCSUM'} | {f'CH{ch}INV' for ch in 'ABCD'}
SCOPE_POSITIVE = {'HORIZVAL'} | {f'CH{ch}VAL' for ch in 'ABCD'}
FIELD = re.compile(r'(?:[^",]|"(?:[^"]|"")*")*')


@dataclass(frozen=True)
class Instrument:
    ref: str
    kind: str
    pins: dict
    config: dict
    sdf_ref: str | None


class DigitalTap(Instrument):
    """Internal input-only VSM model using the four pins of the scope symbol."""

    dll = 'PRQ_WAVE.DLL'


class AnalogTap(Instrument):
    """Fixed SPICE callback model. An explicit plan may enable one PWL source."""

    dll = 'PRQ_ANALOG.DLL'


class RunFixture(Instrument):
    """Internal simulation-time transport. No user-selected DLLs."""

    dll = 'PRQ_RUN.DLL'


class JointStimulus(Instrument):
    """Test fixture only. The public instrument plan cannot select a driver."""

    dll = 'PRQ_JOINT.DLL'


@dataclass(frozen=True)
class InstrumentPlan:
    instruments: tuple[Instrument, ...]
    base: tuple[set, set] | None


def require(test, message):
    if not test:
        raise ValueError(message)


def keys(data, required, optional, where):
    require(isinstance(data, dict), f'{where}: expected an object')
    require(required <= data.keys() <= required | optional, f'{where}: missing or unknown fields')


def read_json(path):
    def unique(items):
        obj = dict(items)
        require(len(obj) == len(items), 'duplicate JSON key')
        return obj

    return json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=unique)


def endpoint(text):
    require(isinstance(text, str) and '.' in text, f'invalid endpoint {text!r}')
    ref, pin = text.split('.', 1)
    require(ref and pin and not any(c.isspace() or c == ',' for c in text), f'invalid endpoint {text!r}')
    return ref.upper(), pin.upper()


def decimal_value(value):
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f'invalid decimal setting {value!r}') from None
    require(number.is_finite(), f'invalid decimal setting {value!r}')
    return number


def _settings(kind, settings):
    if kind in DC_MODELS:
        keys(settings, {'STATE'}, {'LOAD'} if kind == 'dcVoltmeter' else set(), 'config')
        require(type(settings['STATE']) is int and settings['STATE'] in (2, 3, 4, 5), 'invalid config.STATE')
        if 'LOAD' in settings:
            load = settings['LOAD']
            require(isinstance(load, str) and re.fullmatch(r'[1-9][0-9]{0,8}(?:\.[0-9]{1,6})?[kM]?', load),
                    'invalid config.LOAD')
        return settings
    if kind == 'logicAnalyser':
        keys(settings, set(), {'HORIZVAL', 'HORIZSCALE', 'TRIGGERPOS'}, 'config')
        if 'HORIZSCALE' in settings:
            require(type(settings['HORIZSCALE']) is int and settings['HORIZSCALE'] in
                    (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000), 'invalid config.HORIZSCALE')
        if 'HORIZVAL' in settings:
            value = decimal_value(settings['HORIZVAL'])
            require(value in {Decimal(i).scaleb(p) for i in (1, 2, 5) for p in range(-10, 0)} and
                    Decimal('5e-10') <= value <= Decimal('5e-4'), 'invalid config.HORIZVAL')
        if 'TRIGGERPOS' in settings:
            require(type(settings['TRIGGERPOS']) is int and 0 <= settings['TRIGGERPOS'] <= 100,
                    'invalid config.TRIGGERPOS')
        return settings
    if kind == 'i2cDebugger':
        require(settings == {}, 'passive i2cDebugger config must be empty')
        return settings
    required = {'BAUDRATE', 'DATABITS', 'PARITY', 'STOPBITS'} if kind == 'virtualTerminal' else {'HORIZVAL'}
    supported = set(TERMINAL_SETTINGS) if kind == 'virtualTerminal' else SCOPE_SETTINGS
    keys(settings, required, supported - required, 'config')
    for name, value in settings.items():
        if kind == 'virtualTerminal':
            require(type(value) is (str if name == 'PARITY' else int) and value in TERMINAL_SETTINGS[name],
                    f'invalid config.{name} {value!r}')
        elif name in SCOPE_FLAGS:
            require(type(value) is bool, f'config.{name} requires a boolean')
        else:
            require(type(value) in (int, float, str), f'invalid config.{name} {value!r}')
            number = decimal_value(value)
            require(name not in SCOPE_POSITIVE or number > 0, f'config.{name} must be positive')
    return settings


def _sdf_name(text):
    name = text.strip().upper()
    if name.startswith('$II2C'):
        device, marker, suffix = name.partition('#')
        return ' '.join(device.split()) + marker + suffix.strip()
    return name


def _read_plan(path):
    data = read_json(path)
    keys(data, {'schemaVersion', 'instruments'}, {'base'}, 'plan')
    require(type(data['schemaVersion']) is int and data['schemaVersion'] == 1, 'unsupported instrument schemaVersion')
    require(isinstance(data['instruments'], list) and data['instruments'], 'instruments must be a nonempty array')
    return data


def _instruments(rows, *, resolve=endpoint, optional=()):
    instruments = []
    for row in rows:
        keys(row, {'ref', 'kind', 'pins', 'config'}, {'sdfRef', *optional}, 'instrument')
        ref, kind = row['ref'], row['kind']
        require(isinstance(ref, str) and re.fullmatch(r'[A-Z][A-Z0-9_]*', ref), f'invalid instrument ref {ref!r}')
        require(isinstance(kind, str) and kind in DEVICES, f'unknown instrument kind {kind!r}')
        device, _, pins = DEVICES[kind]
        requested = row['pins']
        if kind == 'logicAnalyser':
            keys(requested, set(), set(LOGIC_INPUTS), f'{ref}.pins')
            requested = dict.fromkeys(pins) | requested
        else:
            keys(requested, set(pins), set(), f'{ref}.pins')
        connections = {pin: resolve(target) if target is not None else None for pin, target in requested.items()}
        if kind in DC_MODELS or kind == 'logicAnalyser':
            require(all((p is None and kind == 'logicAnalyser') or (p and p[0] != '@LOCAL')
                        for p in connections.values()), f'{ref} requires baseline targets')
            if kind == 'dcAmmeter':
                require(connections['+'] != connections['-'], f'{ref} requires a series connection')
        if kind == 'i2cDebugger':
            sda, scl = connections['SDA'], connections['SCL']
            require(sda != scl and all(p and p[0] not in {'@LOCAL', '@RAIL'} for p in (sda, scl)),
                    f'{ref}.SDA and SCL require distinct baseline signal pins')
        require(any(connections.values()), f'{ref} needs at least one connected pin')
        sdf_ref = row.get('sdfRef')
        if 'sdfRef' in row:
            if kind == 'i2cDebugger' and isinstance(sdf_ref, str):
                sdf_ref = _sdf_name(sdf_ref)
            require(isinstance(sdf_ref, str) and re.fullmatch(re.escape(device) + r'#[0-9A-F]+', sdf_ref),
                    f'invalid {ref}.sdfRef {sdf_ref!r}')
        instruments.append(Instrument(ref, kind, connections, _settings(kind, row['config']), sdf_ref))
    refs = {i.ref for i in instruments}
    sdf_refs = {i.sdf_ref for i in instruments if i.sdf_ref}
    require(len(refs) == len(instruments), 'duplicate instrument ref')
    require(len(sdf_refs) == sum(i.sdf_ref is not None for i in instruments), 'duplicate instrument sdfRef')
    local = {}
    for inst in instruments:
        require(not any(target and target[0] in refs for target in inst.pins.values()),
                f'{inst.ref} must connect through a baseline endpoint')
        for target in inst.pins.values():
            if target and target[0] == '@LOCAL':
                local[target] = local.get(target, 0) + 1
    require(all(count >= 2 for count in local.values()), 'local instrument nets require at least two pins')
    return tuple(instruments)


def load_plan(path):
    """Load the standalone v1 instrument description, optionally with a base netlist."""
    data = _read_plan(path)
    instruments = _instruments(data['instruments'])
    base = None
    if 'base' in data:
        row = data['base']
        keys(row, {'parts', 'nets'}, set(), 'base')
        require(isinstance(row['parts'], list) and all(isinstance(ref, str) and re.fullmatch(r'[A-Z0-9_]+', ref)
                                                   for ref in row['parts']), 'invalid base.parts')
        require(len(set(row['parts'])) == len(row['parts']), 'duplicate base.parts')
        require(isinstance(row['nets'], list) and all(isinstance(net, list) and net for net in row['nets']),
                'base.nets must contain nonempty arrays')
        nets = [list(map(endpoint, net)) for net in row['nets']]
        flat = [pin for net in nets for pin in net]
        require(len(set(flat)) == len(flat), 'duplicate endpoint in base.nets')
        base = set(row['parts']), {frozenset(net) for net in nets}
    plan = InstrumentPlan(instruments, base)
    if base is not None:
        extend_expected_networks(*base, plan)
    return plan


def extend_expected_networks(parts, nets, plan):
    """Extend baseline SDF equivalence classes without changing the supplied sets."""
    parts = set(parts)
    extended = [set(net) for net in nets]
    by_pin = {}
    for index, net in enumerate(extended):
        for pair in net:
            require(pair not in by_pin and (pair[0] in parts or pair[0] == '@RAIL'),
                    f'invalid baseline endpoint {pair}')
            by_pin[pair] = index
    local = {}
    for inst in plan.instruments:
        require(inst.ref not in parts, f'{inst.ref} collides with a baseline part')
        if inst.kind == 'dcAmmeter':
            pos, neg = inst.pins['+'], inst.pins['-']
            require(pos in by_pin and neg in by_pin and extended[by_pin[pos]] == {pos, neg}
                    and not any(p[0].startswith('@') for p in (pos, neg)), f'{inst.ref} requires a two-pin net')
            extended[by_pin[pos]].remove(neg)
            by_pin[neg] = len(extended)
            extended.append({neg})
        for pin, target in inst.pins.items():
            pair = (inst.ref, pin)
            if inst.kind == 'logicAnalyser' and pin in LOGIC_BUSES:
                require(target is None, 'logicAnalyser bus wiring unsupported')
                extended.extend({(inst.ref, pin[:2] + str(bit))} for bit in range(8))
            elif target is None:
                extended.append({pair})
            elif target[0] == '@LOCAL':
                local.setdefault(target, set()).add(pair)
            else:
                require(target in by_pin, f'{inst.ref}.{pin} target {".".join(target)} is missing from baseline')
                net = extended[by_pin[target]]
                if inst.kind == 'i2cDebugger' and pin in ('SDA', 'SCL'):
                    other = 'SCL' if pin == 'SDA' else 'SDA'
                    require(inst.pins[other] not in net and all(name != other for _, name in net),
                            f'{inst.ref}.{pin} shares a network with {other}')
                net.add(pair)
        parts.add(inst.ref)
    extended.extend(local.values())
    return parts, {frozenset(net) for net in extended}


def _fields(line):
    # SDF also quotes property values after KEY=, which csv.reader treats as plain text.
    data = []
    pos = 0
    while True:
        field = FIELD.match(line, pos)
        pos = field.end()
        data.append(field[0].strip())
        if pos == len(line):
            return data
        require(line[pos] == ',', f'invalid SDF field {line!r}')
        pos += 1


def _unquote(text):
    return text[1:-1].replace('""', '"') if text.startswith('"') and text.endswith('"') else text


def _count(text):
    require(re.fullmatch(r'[0-9]+', text), f'invalid SDF count {text!r}')
    return int(text)


def _parse_sdf(path):
    lines = Path(path).read_text(encoding='latin1').splitlines()
    require(lines and lines[0].startswith('ISIS SCHEMATIC DESCRIPTION FORMAT '), 'invalid SDF header')
    designs = [row.partition(':')[2].strip() for row in lines[:12] if row.startswith('Design:')]
    require(len(designs) == 1 and designs[0].lower().endswith('.pdsprj'), 'invalid SDF Design')
    sections = {}
    rows = None
    for line in lines[1:]:
        line = line.strip()
        if line.startswith('*'):
            label, sep, count = line.partition(',')
            rows = []
            if label in {'*PARTLIST', '*NETLIST'}:
                require(sep and label not in sections, f'invalid or duplicate {label}')
                sections[label] = (_count(count.strip()), rows)
        elif rows is not None and line:
            rows.append(_fields(line))
    require({'*PARTLIST', '*NETLIST'} <= sections.keys(), 'SDF requires PARTLIST and NETLIST')
    part_count, rows = sections['*PARTLIST']
    require(part_count == len(rows), 'SDF PARTLIST count mismatch')
    parts = {}
    for row in rows:
        require(len(row) >= 3 and all(row[:2]), f'invalid SDF part {row}')
        ref, device = (_sdf_name(_unquote(x)) for x in row[:2])
        pairs = [col.partition('=') for col in row[3:] if '=' in col]
        properties = {key.strip().upper(): _unquote(value.strip()) for key, _, value in pairs}
        require(ref not in parts and len(pairs) == len(properties), f'duplicate SDF part or property {ref}')
        parts[ref] = (device, properties)
    net_count, rows = sections['*NETLIST']
    nets = {}
    remaining = 0
    for index, row in enumerate(rows):
        if remaining:
            require(len(row) in (2, 3), f'invalid SDF endpoint {row}')
            ref, kind, *pin = (_sdf_name(_unquote(x)) for x in row)
            require(ref and (kind in MARKERS if not pin else pin[0] and kind in PIN_TYPES),
                    f'invalid SDF endpoint {row}')
            nets[name].append((ref, kind, pin[0] if pin else ''))
            remaining -= 1
            continue
        require(len(row) >= 2 and row[0], f'invalid SDF network {row}')
        name = _unquote(row[0]).upper()
        remaining = _count(row[1])
        require(name not in nets and remaining and index + remaining < len(rows), f'invalid SDF network {row}')
        nets[name] = []
    require(net_count == len(nets), 'SDF NETLIST count mismatch')
    return designs[0], parts, nets


def _bindings(plan, parts, errors, *, sdf=False):
    bindings = {}
    for inst in sorted(plan.instruments, key=lambda i: i.sdf_ref is None):
        device, dll, _ = DEVICES[inst.kind]
        if isinstance(inst, (DigitalTap, JointStimulus, RunFixture, AnalogTap)):
            dll = inst.dll
        candidates = [ref for ref in parts if ref not in bindings and
                      re.fullmatch(re.escape(device) + r'#[0-9A-F]+', ref)]
        if inst.sdf_ref:
            candidates = [ref for ref in candidates if ref == inst.sdf_ref]
        if len(candidates) != 1:
            errors.append(f'{inst.ref}: expected one {inst.sdf_ref or device}, found {candidates}')
            continue
        ref = candidates[0]
        bindings[ref] = inst
        model, properties = parts[ref]
        if model != device or properties.get('MODDLL', '').strip().upper() != dll:
            errors.append(f'{inst.ref}: model {model!r}, MODDLL {properties.get("MODDLL")!r}')
        if inst.kind == 'i2cDebugger':
            # The monitor must neither acknowledge the OLED's address nor queue transmissions.
            for key in ('ADDRESS1', 'ADDRESS2'):
                if properties.get(key, '').strip():
                    errors.append(f'{inst.ref}.{key} must be unset for passive monitoring')
            if properties.get('AUTOLOAD', '').strip() != '0':
                errors.append(f'{inst.ref}.AUTOLOAD: expected 0, found {properties.get("AUTOLOAD")!r}')
        # 8.17 omits the internal READOUT model file from the logical SDF, but never from ROOT.DSN.
        if inst.kind in DC_MODELS and (not sdf or 'MODFILE' in properties) and properties.get('MODFILE') != DC_MODELS[inst.kind]:
            errors.append(f'{inst.ref}.MODFILE: expected {DC_MODELS[inst.kind]}')
        for key, expected in inst.config.items():
            actual = properties.get(key)
            if isinstance(expected, bool):
                expected = str(expected).upper()
            elif inst.kind in ('oscilloscope', 'logicAnalyser') and actual is not None:
                try:
                    actual, expected = decimal_value(actual), decimal_value(expected)
                except ValueError:
                    pass
            if actual is None or (str(actual).upper() != str(expected).upper() and actual != expected) or (
                    key == 'LOAD' and actual != expected):
                errors.append(f'{inst.ref}.{key}: expected {expected!r}, found {actual!r}')
    return bindings


def verify_instrument_sdf(path, plan, *, parts=None, nets=None, schematic=None, design=None):
    """Compare full logical SDF, returning missing/extra parts, nets and configuration errors."""
    require((parts is None) == (nets is None) and (schematic is None or parts is None), 'ambiguous baseline')
    if schematic is not None:
        from core.sdf_verifier import _build_expected_sets

        parts, nets = _build_expected_sets(schematic)
    if parts is None:
        require(plan.base is not None, 'a baseline is required')
        parts, nets = plan.base
    elif plan.base is not None:
        require(set(parts) == plan.base[0] and set(nets) == plan.base[1], 'supplied baseline differs from plan.base')
    expected_parts, expected_nets = extend_expected_networks(parts, nets, plan)
    observed_design, raw_parts, raw_nets = _parse_sdf(path)
    if design is not None:
        require(observed_design.casefold() == design.casefold(), f'SDF Design mismatch: {observed_design!r}')
    errors = []
    bindings = _bindings(plan, raw_parts, errors, sdf=True)
    refs = {raw: bindings[raw].ref if raw in bindings else raw.partition(':')[0] for raw in raw_parts}
    for raw in refs:
        ref, _, unit = raw.partition(':')
        inst = schematic.components.get(ref) if schematic is not None else None
        if inst is not None and (unit or 'A') != inst.part:
            errors.append(f'{raw}: expected schematic unit {inst.part}')
    require(len(set(refs.values())) == len(refs), 'SDF has repeated normalized part references')
    rails_used = any(ref == '@RAIL' for net in expected_nets for ref, _ in net)
    observed_nets = set()
    seen = set()
    for name, rows in raw_nets.items():
        members = set()
        rail_names = set()
        # Without a schematic, the exported PR identifies the physical rail
        # of the configurable VCC terminal. Never merge distinct PR records.
        physical = {raw for raw, kind, _ in rows if kind == 'PR'}
        vcc = getattr(schematic, 'vcc_rail', '3V3' if physical == {'VCC/VDD'} else '5V')
        if getattr(schematic, 'vcc_rail', None) == '3V3' and 'VCC/VDD' in physical:
            if {raw for raw, kind, _ in rows if kind == 'PT'} != {'VCC'}:
                errors.append(f'{name}: VCC/VDD 应只含 VCC 端子')
        for raw, kind, pin in rows:
            if kind in MARKERS:
                if kind in {'PR', 'PT'}:
                    rail_names.add(vcc if (raw, kind) == ('VCC', 'PT') else RAILS.get(raw, raw))
                continue
            require(raw in refs, f'{name}: unknown SDF part {raw}')
            pair = (refs[raw], pin)
            if raw in bindings:
                kinds = LOGIC_SDF if bindings[raw].kind == 'logicAnalyser' else DEVICES[bindings[raw].kind][2]
                if kinds.get(pin) != kind:
                    errors.append(f'{name}: unexpected instrument endpoint {raw},{kind},{pin}')
            if schematic is not None and not getattr(schematic, 'arm', False) and raw not in bindings:
                inst = schematic.components.get(pair[0])
                if inst is not None:
                    for hidden, number in inst.footprint.hidden_power_pins.items():
                        if pin in (hidden.upper(), number.upper() if number else ''):
                            pair = (pair[0], 'VCC' if hidden.upper() in ('VCC', 'VDD', '+5V') else 'GND')
                            break
            require(pair not in seen, f'{name}: duplicate SDF endpoint {pair}')
            seen.add(pair)
            members.add(pair)
        require(members, f'{name}: SDF network has no device pins')
        if rails_used:
            members.update(('@RAIL', rail) for rail in rail_names)
        observed_nets.add(frozenset(members))
    missing_parts = sorted(expected_parts - set(refs.values()))
    extra_parts = sorted(set(refs.values()) - expected_parts)
    missing_nets = sorted(sorted(net) for net in expected_nets - observed_nets)
    extra_nets = sorted(sorted(net) for net in observed_nets - expected_nets)
    return dict(matched=not (missing_parts or extra_parts or missing_nets or extra_nets or errors),
                design=observed_design, missingParts=missing_parts, extraParts=extra_parts,
                missingNets=missing_nets, extraNets=extra_nets, errors=errors,
                instruments={inst.ref: raw for raw, inst in bindings.items()},
                expectedParts=len(expected_parts), actualParts=len(refs),
                expectedNets=len(expected_nets), actualNets=len(observed_nets))
