"""Validate the manifest interface and check the normalized project in Logisim."""

from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from models import fields, integer

HOME = Path.home() / '.cache' / 'circ-compose'
CHECKER = Path(__file__).resolve().with_name('CircuitCheck.java')


def tools(*, doctor=False):
    sys.path.append(str(HOME / 'logisim-toolkit'))
    os.environ.setdefault('LOGISIM_JAR', str(HOME / 'logisim-evolution-3.9.0-all.jar'))
    if Path('/opt/homebrew/opt/openjdk@21/bin/java').is_file():
        os.environ.setdefault('JAVA_HOME', '/opt/homebrew/opt/openjdk@21')
    try:
        from logisim import generate, io, jar, lint
    except ImportError as exc:
        raise RuntimeError(f'{exc}. See references/setup.md for logisim-toolkit') from exc
    java = Path(jar.find_java())
    env = {'java': str(java), 'jar': str(jar.find_jar()), 'toolkit': str(Path(io.__file__).parent)}
    if doctor:
        return env
    with ZipFile(jar.find_jar()) as archive:
        if b'Implementation-Version: 3.9.0' not in archive.read('META-INF/MANIFEST.MF').splitlines():
            raise ValueError('expected Logisim-evolution 3.9.0')
    javac = java.with_name('javac' + java.suffix)
    for executable in (java, javac):
        version = subprocess.run([executable, '-version'], text=True, capture_output=True,
                                 check=True, timeout=15)
        major = re.search(r'(?:version "|javac )(\d+)', version.stdout + version.stderr)
        if not major or int(major[1]) < 21:
            raise RuntimeError(f'expected JDK 21+ at {executable}')
    return env


def read_project(path, strict=False):
    root = ET.parse(path).getroot()
    if root.tag != 'project':
        raise ValueError('expected a Logisim project')
    libraries = list(root.iter('lib'))
    libs = {lib.get('name'): lib.get('desc', '') for lib in libraries}
    external = [lib.get('desc', '') for lib in libraries if not lib.get('desc', '').startswith('#')]
    if strict and (None in libs or len(libs) != len(libraries)):
        raise ValueError('missing or duplicate library ID')
    if strict and (root.get('source') != '3.9.0' or external):
        raise ValueError('native checks require a self-contained 3.9.0 project with built-in libraries')
    circuits = {}
    for circuit in root.findall('circuit'):
        name = circuit.get('name')
        if not name or name in circuits:
            raise ValueError(f'missing or duplicate circuit name: {name!r}')
        pins, components = [], Counter()
        for comp in circuit.findall('comp'):
            kind = comp.get('name')
            components[kind] += 1
            if kind != 'Pin' or libs.get(comp.get('lib')) != '#Wiring':
                continue
            attrs = {a.get('name'): a.get('val', a.text) for a in comp.findall('a')}
            output = attrs.get('output') == 'true' or attrs.get('type') == 'output'
            width = int(attrs.get('width', 1))
            if strict and not 1 <= width <= 64:
                raise ValueError(f'invalid pin width {width} in {name}')
            pins.append((attrs.get('label', ''), 'out' if output else 'in', width))
        circuits[name] = {'pins': sorted(pins), 'components': components, 'wires': len(circuit.findall('wire'))}
    main = root.find('main')
    if strict and (main is None or main.get('name') not in circuits or len(root.findall('main')) != 1):
        raise ValueError('expected one main referencing an existing circuit')
    return {'source': root.get('source'), 'main': main.get('name') if main is not None else None,
            'external': external, 'circuits': circuits}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def load(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique)


def vectors(steps, pins, *, observe=False):
    if steps is None:
        return ''
    if not isinstance(steps, list) or not steps:
        raise ValueError('steps must be a nonempty array')
    inputs = {key: width for key, direction, width in pins if direction == 'in'}
    outputs = {key: width for key, direction, width in pins if direction == 'out'}
    if (not inputs or not outputs or len(inputs.keys() | outputs.keys()) != len(pins)
            or any(not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', key) for key, _, _ in pins)):
        raise ValueError('steps require unique named input and output pins on the selected circuit')
    rows = []
    for index, step in enumerate(steps, 1):
        fields(step, ['in'], ['expect'])
        fields(step['in'], inputs)
        for key, width in inputs.items():
            integer(step['in'], key, 0, (1 << width) - 1)
        if 'expect' in step:
            fields(step['expect'], [], outputs)
            if not step['expect']:
                raise ValueError(f'empty expect at step {index}')
            for key, value in step['expect'].items():
                if value != 'U' * outputs[key]:
                    integer(step['expect'], key, 0, (1 << outputs[key]) - 1)
        rows.append('\t'.join(f'{key}={step["in"][key]}' for key in inputs) + '\n')
    if not observe and not any('expect' in step for step in steps):
        raise ValueError('supply at least one expected output')
    return ''.join(rows)


def diagnose(path):
    import guards
    import layout
    from logisim import io, lint
    project = io.load(path)
    original = lint.lint(project)
    guards.check_findings(original)
    with guards.pin_label_geometry(project):
        measured = lint.lint(project, config=lint.LintConfig(max_crossings=0))
    stats = layout.metrics(measured)
    stats['toolkitLabelWarnings'] = [str(i) for i in original if i.code == 'label-overlap']
    # Keep the normal crossing threshold for warnings. Only label geometry changed.
    findings = [i for i in original if i.code != 'label-overlap']
    findings.extend(i for i in measured if i.code == 'label-overlap')
    findings.sort(key=lambda i: (i.circuit, i.code))
    stats['wireLength'] = 0
    for circuit in project.circuits:
        layer = stats['byCircuit'].setdefault(circuit.name, {'raw': {}, 'unique': {}, 'errors': 0, 'crossings': 0})
        layer['wireLength'] = sum(wire.length for wire in circuit.wires)
        stats['wireLength'] += layer['wireLength']
    unknown = [str(i) for i in findings if i.code == 'unknown-geometry']
    return {'connectivity': 'unchecked' if unknown else 'passed', 'unknownGeometry': unknown,
            'layout': stats, 'visual': 'unchecked',
            'warnings': [str(i) for i in findings if i.severity == 'warning']}


def check(raw, saved, steps, env, *, trace=False, circuit=None, probes=(), goals=None):
    before = read_project(raw, strict=True)
    if circuit is None:
        circuit = before['main']
    if circuit not in before['circuits']:
        raise ValueError(f'unknown circuit {circuit!r}')
    pinout = before['circuits'][circuit]['pins']
    data = vectors(steps, pinout, observe=trace)
    cmd = [env['java'], '-Djava.awt.headless=true', '-cp', env['jar'], str(CHECKER), str(raw), str(saved)]
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as folder:
        if circuit != before['main'] or probes:
            cmd.append(circuit)
        if probes:
            if len(set(probes)) != len(probes) or any(not p.strip() or len(p.splitlines()) != 1
                                                      or p != p.strip() for p in probes):
                raise ValueError('expected unique nonempty probe paths, one per line')
            watch = Path(folder) / 'probes.txt'
            watch.write_text('\n'.join(probes) + '\n', encoding='utf-8')
            cmd.append(str(watch))
        run = subprocess.run(cmd, input=data, capture_output=True, encoding='utf-8', timeout=120)
    if run.returncode or not saved.is_file():
        raise RuntimeError(run.stderr.strip() or 'Logisim did not save the project')
    after = read_project(saved, strict=True)
    # Logisim splits wires at junctions when saving. Compare interfaces and component counts.
    def signature(project):
        return project['main'], {k: (v['pins'], v['components']) for k, v in project['circuits'].items()}
    if signature(before) != signature(after):
        raise ValueError('main, circuits, components or pins changed during Logisim round trip')
    report = dict(after, native='reopened', structure='passed', compatibility={'3.9.0':'reopened', 'gui':'unchecked'},
                  **diagnose(saved))
    rows = run.stdout.splitlines()
    if len(rows) != len(steps or []):
        raise RuntimeError('unexpected simulation result count')
    observed = []
    assertions = Counter()
    outputs = {name for name, direction, width in pinout if direction == 'out'}
    first_failure = None
    for index, (step, row) in enumerate(zip(steps or [], rows), 1):
        head, *values = row.split('\t')
        pairs = unique(pair.split('=', 1) for pair in values)
        if head != 'RESULT' or pairs.keys() != outputs | {f'@{i}' for i in range(len(probes))}:
            raise ValueError(f'step {index}: invalid output {row}')
        actual = {k: int(v) if v.isdecimal() else v for k, v in pairs.items()}
        samples = {path: actual.pop(f'@{i}') for i, path in enumerate(probes)}
        expected = step.get('expect', {})
        assertions.update(expected.keys())
        errors = [f'{key} expected {value}, got {actual[key]}' for key, value in expected.items()
                  if actual[key] != value]
        errors.extend(f'{key} has error bits {v}' for key, v in actual.items() if 'E' in str(v))
        if trace:
            observed.append({'step': index, 'in': step['in'], 'expect': expected, 'actual': actual, 'errors': errors})
            if probes:
                observed[-1]['probes'] = samples
        if errors and first_failure is None:
            first_failure = {'step': index, 'errors': errors}
            if not trace:
                raise ValueError(f'step {index} {step["in"]}: {", ".join(errors)}')
    report.update(simulation='failed' if first_failure else ('passed' if assertions else 'unchecked'),
                  steps=len(rows), assertions=sum(assertions.values()),
                  coverage={'asserted': dict(assertions), 'unasserted': sorted(outputs - assertions.keys()),
                            'distinctInputs': len(set(data.splitlines())), 'status': 'measured' if rows else 'unchecked'})
    from coverage_report import analyze
    report['testedCircuit'] = circuit
    report['coverage'].update(analyze(saved, circuit, steps, pinout, goals))
    if goals is not None:
        report['coverageGoals'] = goals
    if trace:
        report.update(trace=observed, firstFailure=first_failure)
    return report
