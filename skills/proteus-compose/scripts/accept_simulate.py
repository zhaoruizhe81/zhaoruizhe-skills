"""Run real cold starts, evidence-loss controls and engine-free replays in fresh directories."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proteus_compose.snapshots import fingerprint, read_json
from proteus_compose.ucsim import save


BASE = Path('examples/e1_key')
SCENARIOS = ['idle', 'k1', 'k2', 'k3', 'k4', 'switch', 'combo', 'release', 'pulse', 'bounce']
NEGATIVES = {'constant': ('idle', BASE / 'firmware/constant.hex'),
             'wrong_dir': ('k2', Path('tests/fixtures/wrong_dir.hex')),
             'half_time': ('idle', Path('tests/fixtures/half_time.hex'))}
GAPS = ['disconnected', 'truncated', 'unknown']


def inject(kind, argv):
    # Test runner only. The public CLI always uses unmodified inputs and observations.
    from unittest.mock import patch
    from proteus_compose import cli, ucsim_backend as backend
    commands, capture = backend._commands, backend.UcsimEngine.capture

    def disconnected(*args):
        return [c for c in commands(*args) if c != 'set hw port[1] 0xfd']

    def missing(*args):
        trace = capture(*args)
        if kind == 'unknown':
            trace['signals']['U1.P3'][10][1] = 'XX'
        else:
            trace['endUs'] = 3200000
            for seq in [*trace['signals'].values(), trace['reads']]:
                seq[:] = [e for e in seq if e[0] <= trace['endUs']]
            trace['readWindows'] = [[0, trace['endUs']]]
        return trace

    target = (backend, '_commands', disconnected) if kind == 'disconnected' else (backend.UcsimEngine, 'capture', missing)
    with patch.object(*target):
        return cli.main(argv)


def check(ok, detail):
    if not ok:
        raise RuntimeError(str(detail))


def launch(command, dest, expected):
    proc = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=100)
    check(proc.returncode == expected, (dest, proc.returncode, proc.stdout[-1000:], proc.stderr[-500:]))
    result = read_json(dest / 'simulate.report.json')
    check(result == json.loads(proc.stdout) and result['exitCode'] == expected, dest)
    check(result['checks']['offlineExecution'] == 'pass' and result['checks']['function'] == 'untested', dest)
    save(dest / 'command.json', {'argv': [str(c) for c in command], 'exitCode': proc.returncode})
    return result


def inspect(name, folder, result):
    events = [json.loads(line) for line in (folder / 'trace.jsonl').read_text('utf-8').splitlines()]
    p3 = [(e['atUs'], e['value']) for e in events if e.get('signal') == 'U1.P3']
    samples = [(e['atUs'], e['value']) for e in events if e['type'] == 'read']
    if name in ('pulse', 'bounce'):
        first = [(t, v) for t, v in samples if 3000000 <= t < 3060000]
        want = ['FE', 'FF', 'FE', 'FF', 'FE', 'FE'] if name == 'bounce' else ['FE'] + ['FF'] * 5
        check([v for t, v in first] == want, first)
        if name == 'bounce':
            check(first[-1][0] <= p3[10][0] < 3070000, (first, p3[10]))
    if name in GAPS:
        check(result['checks']['offlineFunction'] == 'untested', (name, result['checks']))
        check(result['evaluation']['assertions'][0]['status'] == 'pass', name)
    if name == 'disconnected':
        check(result['checks']['offlineInput'] == 'untested', name)
    if name in NEGATIVES:
        diff = result['evaluation']['firstDifference']
        check(diff and result['checks']['offlineFunction'] == 'fail', (name, diff))
        if name == 'constant':
            check([v for t, v in p3] == ['FF', 'FE'] and diff['atUs'] == p3[1][0] + 255000, diff)
        if name == 'wrong_dir':
            check(p3[10][1] == 'FE' and diff['atUs'] == p3[10][0], diff)
        if name == 'half_time':
            check(p3[2][0] - p3[1][0] < 130000 and diff['atUs'] == p3[2][0], diff)


def trial(name, root, sim, electrical):
    scenario, override = NEGATIVES.get(name, ('k2' if name in GAPS else name, None))
    common = ['simulate', BASE / 'manifest.json', '--scenario', BASE / 'scenarios' / f'{scenario}.json']
    if override:
        common.extend(['--hex', override])
    if electrical:
        common.extend(['--electrical', electrical])
    prefix = [sys.executable, '-B', '-X', 'utf8', '-S']
    cli = prefix + ['prq.py']
    launch_cmd = prefix + ['scripts/accept_simulate.py', '--inject', name] if name in GAPS else cli
    expected = 3 if name in GAPS else 1 if override else 0
    folder = root / name
    result = launch(launch_cmd + common + ['--sim', sim, '-o', folder], folder, expected)
    inspect(name, folder, result)
    replay = folder / 'replay'
    repeat = launch(cli + common + ['--replay', folder, '-o', replay], replay, expected)
    for key in ('binding', 'traceSha256', 'evaluation', 'observations', 'exitCode'):
        check(result[key] == repeat[key], f'{name}: replay differs in {key}')
    return {'exitCode': expected, 'binding': result['binding'], 'trace': result['traceSha256'],
            'evaluation': fingerprint(result['evaluation']), 'firstDifference': result['evaluation']['firstDifference']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sim', type=Path, required=True)
    parser.add_argument('--electrical', type=Path)
    parser.add_argument('--rounds', type=int, default=3)
    parser.add_argument('-o', '--out', type=Path, required=True)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error('rounds must be positive')
    args.out.mkdir(parents=True)
    os.environ.pop('UCSIM_51', None)
    baseline = None
    for index in range(1, args.rounds + 1):
        root = args.out.absolute() / str(index)
        results = {}
        for name in [*SCENARIOS, *NEGATIVES, *GAPS]:
            results[name] = trial(name, root, args.sim.resolve(), args.electrical)
            print(index, name, results[name]['exitCode'], flush=True)
        save(root / 'results.json', results)
        if baseline is None:
            baseline = results
        check(results == baseline, f'round {index} inconsistent')
    save(args.out / 'summary.json', {'rounds': args.rounds, 'cases': baseline, 'status': 'pass'})


if __name__ == '__main__':
    if sys.argv[1:2] == ['--inject'] and sys.argv[2] in GAPS:
        raise SystemExit(inject(sys.argv[2], sys.argv[3:]))
    main()
