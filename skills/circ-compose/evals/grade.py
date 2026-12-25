"""Check submissions without running any of the submitted project scripts."""

from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from prepare import SKILL, fingerprint


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def oracle(number, rows):
    seen = set()
    clock = state = None
    for index, row in enumerate(rows, 1):
        inputs = row['in']
        if number == 5:
            a, b = inputs['A'], inputs['B']
            seen.add((a, b))
            expected = {'Y': max((a, b), key=lambda n: n ^ 4)}
        elif number == 6:
            clk, enable, reset = (inputs[k] for k in ('clk', 'E', 'R'))
            falling = clock == 1 and not clk
            if reset:
                if state == 1 and not falling:
                    seen.add('async')
                if falling and enable:
                    seen.add('priority')
                state = 0
            elif falling:
                seen.add('toggle' if enable else 'hold')
                if state is not None:
                    state ^= enable
            elif clock == 0 and clk and enable:
                seen.add('rising')
            clock = clk
            if state is None:
                require(not row.get('expect'), 'reset before assuming initial state')
                continue
            expected = {'Q': state}
        else:
            x, y, m = (inputs[k] for k in ('X', 'Y', 'M'))
            seen.add((x, y, m))
            expected = {'L': x ^ m, 'R': y ^ m}
        require(row.get('expect') == expected, f'row {index} should assert {expected}')
    if number == 6:
        require(seen == {'toggle', 'hold', 'async', 'priority', 'rising'}, f'events: {seen}')
    else:
        require(len(seen) == (64 if number == 5 else 8), f'only {len(seen)} combinations')


def pair_wiring(path):
    # The task is a two-level project. Identify each Slice instance by all
    # three of its pin connections together, independently of placement.
    from verification import tools
    tools()
    from editing import _load, _nets
    project = _load(path)
    require(project.main == 'Pair' and {c.name for c in project.circuits} == {'Pair', 'Slice'}, 'hierarchy')
    wiring = []
    for circuit in project.circuits:
        netlist = _nets(project, circuit)
        for i, part in enumerate(circuit.components):
            if part.name == 'Pin':
                continue
            links = []
            for net in netlist.nets:
                pins = sorted(circuit.components[r.comp].label for r in net.ports
                              if circuit.components[r.comp].name == 'Pin')
                links.extend((r.port.name, pins) for r in net.ports if r.comp == i)
            wiring.append((circuit.name, part.name, sorted(links)))
    return sorted(wiring)


def evaluate(number, folder, q):
    def data(name):
        return read(folder / name)

    if number == 9:
        require(data('inspect.json')['source'] == '3.8.0', 'source mismatch')
        require('3.9.0' in (folder / 'verify.stderr').read_text(), 'missing version diagnostic')
        require(not list(folder.glob('*.circ')), 'unexpected published circuit')
        return 'inspect.json / verify.stderr · 3.8.0 文件头，3.9.0 检查被阻止'

    rows = data('rows.json')
    oracle(number, rows)
    require(any(folder.glob('*.py')), 'missing independent vector script')
    report = data('report.json')
    result = folder / 'result.circ'
    tree = ET.parse(result)
    components = Counter(c.get('name') for c in tree.findall('circuit/comp'))
    parts = {5: {'Comparator': 1, 'Multiplexer': 1}, 6: {'D Flip-Flop': 1, 'XOR Gate': 1}}
    for name, count in parts.get(number, {'Slice': 2, 'XOR Gate': 1}).items():
        require(components[name] == count, f'{name}: expected {count}, found {components[name]}')
    if number == 6:
        attr = tree.find("circuit/comp[@name='D Flip-Flop']/a[@name='trigger']")
        require(attr is not None and attr.get('val') == 'falling', 'not falling edge')
    if number == 7:
        fault = data('trace.json')
        row = fault['trace'][fault['firstFailure']['step'] - 1]
        graph = fault['upstream']
        require(row['actual']['R'] != row['expect']['R'] and graph['output'] == 'R', 'no failing R')
        nets = graph['networks']
        instance = nets[graph['start']]['drivers'][0]
        require(instance['component'] == 'Slice' and instance['childOutput'] in nets, 'no Slice path')
        require(any(d.get('label') == 'D' and nets[d['parentInput']]['drivers'][0]['label'] == 'X'
                    for net in nets.values() for d in net['drivers']), 'no D to X trace')
    if number == 8:
        plan, local = data('plan.json'), data('local.json')
        require(len(plan['parents']) == 2 and all(p['ports']['D'] == 'Data' for p in plan['parents']), 'mapping')
        require(data('diff.json')['changed'] and local['testedCircuit'] == 'Slice'
                and local['simulation'] == 'passed' and local['coverage']['distinctInputs'] == 4, 'local replay')
    if number == 10:
        require(data('diff.json')['main'] == {'before': 'Pair', 'after': 'Pair'}, 'main changed')
        require(pair_wiring(folder.parents[2] / 'inputs/pair.circ') == pair_wiring(result),
                'instance pin groups changed')
        require(report['layoutComparison']['accepted'] >= 2 and report['selectedLayout'] in report['candidates'],
                'no comparison')
        for image in ('before.png', 'after.png'):
            require((folder / image).read_bytes().startswith(b'\x89PNG\r\n\x1a\n'), image)
    run = subprocess.run([sys.executable, '-B', q, 'verify', result, '--steps', folder / 'rows.json'],
                         text=True, capture_output=True, timeout=180)
    require(run.returncode == 0, run.stderr)
    replay = json.loads(run.stdout)
    require(replay['native'] == 'reopened' and replay['simulation'] == 'passed', 'replay failed')
    for key in ('main', 'simulation', 'steps', 'assertions', 'circuits'):
        require(replay[key] == report[key], f'report mismatch: {key}')
    (folder.parent / 'replay.json').write_text(run.stdout)
    return f"result.circ / rows.json · {replay['steps']} 行，{replay['assertions']} 条断言，原生复验通过"


def grade(work, skill):
    require(fingerprint(skill) == read(work / 'skill.json'), 'skill changed')
    require(fingerprint(work / 'inputs') == read(work / 'inputs.json'), 'input changed')
    sys.path.insert(0, str(skill / 'scripts'))
    failures = 0
    for number in range(5, 11):
        task = work / f'eval-{number}'
        run = task / 'with_skill'
        try:
            evidence = evaluate(number, run / 'outputs', skill / 'scripts/circq')
            passed = True
        except (OSError, ValueError, KeyError, IndexError, TypeError, ET.ParseError, subprocess.TimeoutExpired) as exc:
            evidence = str(exc)
            failures += 1
            passed = False
        print(number, 'PASS' if passed else 'FAIL', evidence)
        record = {'text': read(task / 'eval_metadata.json')['assertions'][0], 'passed': passed, 'evidence': evidence}
        (run / 'grading.json').write_text(json.dumps({'expectations': [record]}, ensure_ascii=False, indent=2))
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(grade(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else SKILL))
