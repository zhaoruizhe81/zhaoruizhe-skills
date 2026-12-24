"""Run the digital examples with their exported nets, then replay without a simulator."""
import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proteus_compose.engine import save
from proteus_compose.simulation import simulate


def all_keys():
    actions, rules = [], []
    for index, key in enumerate('0123456789ABCDEF'):
        at = 5 + index * 12
        for offset, state in [(0, 'pressed'), (7, 'released')]:
            actions.append(dict(atMs=at+offset, peripheral='pad', key=key, state=state))
        rules.extend([
            dict(peripheral='pad', fromMs=at+1, untilMs=at+6, pressedKeys=[key]),
            dict(peripheral='digit', fromMs=at+3, untilMs=at+7, display=key),
            dict(peripheral='digit', fromMs=at+10, untilMs=at+12, display=' '),
        ])
    return dict(schemaVersion=2, name='逐键扫描与松开消隐', durationMs=200, actions=actions, expect=rules)


def exercise(args, case, example, override=None, error=None):
    source = ROOT / 'examples' / 'digital' / example
    scenario = source / 'test.json'
    if override:
        spec = json.loads(scenario.read_text(encoding='utf-8'))
        scenario = args.out / (case+'.json')
        save(scenario, override(spec))
    run = SimpleNamespace(manifest=source / 'manifest.json', hex=None, scenario=scenario,
                          electrical=args.projects / example / (example+'.electrical.json'),
                          output=args.out / case, sim=args.sim, replay=None)
    report = simulate(run)
    checks = report['checks']
    if report['exitCode'] != int(bool(error)) or any(checks[k] != 'pass' for k in ('offlineExecution', 'offlineInput')):
        raise RuntimeError(f'{case}: {report.get("reason") or report.get("evaluation", {}).get("firstDifference")}')
    diff = report['evaluation']['firstDifference']
    if (diff or {}).get('kind') != error:
        raise RuntimeError(f'{case}: {diff}')
    run.replay, run.sim, run.output = run.output, None, args.out / 'replay' / case
    replay = simulate(run)
    for key in ('exitCode', 'traceSha256', 'binding', 'evaluation'):
        if replay.get(key) != report[key]:
            raise RuntimeError(f'{case}: replay {key}')
    return dict(exitCode=report['exitCode'], assertions=len(report['evaluation']['assertions']),
                trace=report['traceSha256'], firstDifference=diff)


def wrong(field, value):
    def update(spec):
        next(r for r in spec['expect'] if field in r)[field] = value
        return spec
    return update


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sim', type=Path, required=True)
    parser.add_argument('--projects', type=Path, required=True)
    parser.add_argument('-o', '--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    results = {s: exercise(args, s, s) for s in ('matrix', 'outputs', 'display')}
    results['all-keys'] = exercise(args, 'all-keys', 'matrix', lambda _: all_keys())
    results['wrong-digit'] = exercise(args, 'wrong-digit', 'display', wrong('display', '12'), 'display')
    results['wrong-hz'] = exercise(args, 'wrong-hz', 'outputs', wrong('frequencyHz', 800), 'frequencyHz')
    results['wrong-key'] = exercise(args, 'wrong-key', 'matrix', wrong('pressedKeys', ['F']), 'matrixKey')
    save(args.out / 'results.json', results)
    for case, row in results.items():
        print(case, row['exitCode'], row['assertions'], row['firstDifference'])


if __name__ == '__main__':
    main()
