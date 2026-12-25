"""Cold-start STM32 examples or re-evaluate their evidence with the standard library."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proteus_compose.engine import save
from proteus_compose.simulation import simulate

BASE = ROOT / 'examples' / 'stm32'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def cases():
    """Each negative names the rule that must fail, not just an expected exit code."""
    rows = {}

    def add(name, manifest, spec, fail=None):
        rows[name] = (BASE / manifest, spec, fail)

    def copy(name, parent, fail=None):
        manifest, spec, _ = rows[parent]
        obj = deepcopy(spec)
        obj['name'] = name
        add(name, manifest, obj, fail)
        return obj

    for project, scenario in [('bare', 'button'), ('board', 'button'), ('bare', 'idle'),
                              ('board', 'idle'), ('bare_blink', 'blink'), ('board_blink', 'blink'),
                              ('hse', 'hse'), ('bare', 'multiple'), ('hsi', 'hsi'), ('pll', 'pll')]:
        name = project + ('_'+scenario if scenario in ('idle', 'multiple') else '')
        manifest = project + ('.manifest.json' if project in ('hsi','pll') else '.json')
        add(name, manifest, read(BASE / 'scenarios' / (scenario+'.json')))
    for name in ['bus', 'digital', 'displays', 'motors', 'sensors']:
        add(name, f'lab/{name}.manifest.json', read(BASE / 'lab' / (name+'.json')))

    # HAL reports the compiled HSE_VALUE. Only the physical time base changes.
    pll = copy('pll4', 'pll')
    pll['hseHz'] = 4000000
    rules = pll['expect']
    rules[0].update(hclkHz=36000000, pclk1Hz=18000000, pclk2Hz=36000000, tim2Hz=36000000)
    rules[8]['periodNs'] = 2000000
    rules[9]['periodNs'] = 222222
    rules[11].update(frequencyHz=4500, hzTolerance=25)

    alt = copy('reply', 'bus')
    alt['bus']['uart']['rx'][0]['byte'] = 0x12
    alt['bus']['i2c']['devices']['0x50']['read'] = [0x12,0x34]
    alt['bus']['spi']['read'] = [0xab,0xcd]
    alt['expect'][0].update(rx=[0x12], tx=[85,1,0xed])
    alt['expect'][1]['read'] = [0x12,0x34]
    alt['expect'][2]['read'] = [0xab,0xcd]
    for row, v in zip(alt['expect'][3:], (0x12,0x1234,0xabcd)):
        row['value'] = v

    fail = copy('no-hse', 'pll', 0)
    fail.update(actions=[], peripherals=[], hseHz=0, durationMs=104, expect=fail['expect'][:3])
    fail['expect'][1]['value'] = 0x80000002
    fail['expect'][2]['value'] = 3
    for name, parent, index, fields in [
        ('wrong-edge', 'hsi', 10, dict(edge='rising')),
        ('wrong-prescaler', 'hsi', 9, dict(psc=15)),
        ('wrong-duty', 'hsi', 11, dict(dutyPercent=50)),
        ('wrong-button', 'digital', 3, dict(state='released')),
        ('wrong-led', 'digital', 4, dict(state='off')),
        ('wrong-key', 'digital', 5, dict(pressedKeys=['3'])),
        ('wrong-digit', 'digital', 6, dict(display='13')),
        ('wrong-pwm', 'digital', 7, dict(dutyPercent=50)),
        ('wrong-tone', 'digital', 8, dict(frequencyHz=2000)),
        ('wrong-buzzer', 'digital', 9, dict(state='off')),
        ('wrong-byte', 'bus', 0, dict(tx=[85,1,91])),
        ('late-reply', 'bus', 0, dict(timeoutUs=3948)),
        ('wrong-i2c', 'bus', 1, dict(address=81)),
        ('wrong-spi', 'bus', 2, dict(mode=3)),
        ('wrong-page', 'displays', 1, dict(page=3)),
        ('wrong-column', 'displays', 1, dict(column=61)),
        ('wrong-lcd', 'displays', 2, dict(data=['PA3','PA2','PA4','PA5'])),
        ('wrong-text', 'displays', 2, dict(lines=['STM32F103','LCD 8-bit'])),
        ('wrong-pulse', 'motors', 0, dict(pulseUs=1800)),
        ('reverse', 'motors', 1, dict(direction=0)),
        ('short-step', 'motors', 1, dict(steps=9)),
        ('reverse-dc', 'motors', 2, dict(direction=1)),
    ]:
        copy(name, parent, index)['expect'][index].update(fields)
    copy('rx-error', 'bus', 0)['bus']['uart']['rx'][0]['parityError'] = True
    copy('no-frame', 'bus', 0)['bus']['uart']['rx'] = []
    copy('wrong-adc', 'sensors', 0)['sensors']['adc']['channel'] = 3
    copy('wrong-vref', 'sensors', 0)['sensors']['adc']['vrefMv'] = 3400
    for device, index, start in [('ds18b20',1,7), ('dht11',2,9)]:
        for status, fault in enumerate(['absent','timeout','badChecksum'], 1):
            scenario = copy(device+'-'+fault, 'sensors', index)
            scenario['sensors'][device]['fault'] = fault
            expected = [32768,status] if index == 1 else [32768,32768,status]
            for i, value in enumerate(expected, start):
                scenario['expect'][i]['value'] = value
    return rows


def verify(label, report, fail):
    checks = report['checks']
    if (report['exitCode'] != int(fail is not None) or checks['offlineExecution'] != 'pass'
            or checks['offlineInput'] != 'pass' or checks['execution'] != 'untested'
            or checks['function'] != 'untested'):
        error = report.get('reason') or report.get('evaluation', {}).get('firstDifference')
        raise RuntimeError(f'{label}: {checks} {error}')
    ev = report['evaluation']
    results = ev['results']
    if fail is not None:
        if results[fail]['status'] != 'fail' or not results[fail].get('firstDifference'):
            raise RuntimeError(f'{label}: expected failure at {fail}, got {results[fail]}')
        if label.startswith(('ds18b20-', 'dht11-', 'no-hse')):
            if any(row['status'] != 'pass' for i,row in enumerate(results) if i != fail):
                raise RuntimeError(f'{label}: unexpected firmware recovery {[(i,row.get("firstDifference")) for i,row in enumerate(results) if i!=fail and row["status"]!="pass"]}')
    return dict(trace=report['traceSha256'], assertions=len(results), exitCode=report['exitCode'],
                expectedFailure=fail, firstDifference=ev['firstDifference'])


def exercise(args, label, case, folder, electrical=None):
    manifest, spec, fail = case
    scenario = args.out / 'scenarios' / (label+'.json')
    source = (args.review or args.out) / folder
    job = SimpleNamespace(manifest=manifest, scenario=scenario, output=source,
                          electrical=electrical, sim=None, hex=None, replay=None)
    if args.review:
        report = read(source/'simulate.report.json')
    else:
        report = simulate(job)
    row = verify(label, report, fail)
    job.output = args.out / 'replay' / folder
    job.replay = source
    replay = simulate(job)
    for key in ('exitCode','traceSha256','binding','evaluation'):
        if report[key] != replay.get(key):
            raise RuntimeError(f'{folder}: replay {key}: {replay.get("reason")}')
    # The capture already holds the full trace and inputs. Keep one replay report per run.
    for file in job.output.iterdir():
        if file.name != 'simulate.report.json':
            file.unlink()
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('-o', '--out', required=True, type=Path)
    ap.add_argument('--rounds', type=int, default=3)
    ap.add_argument('--review', type=Path)
    args = ap.parse_args()
    if args.rounds < 1:
        ap.error('rounds must be positive')
    run_cases(args, cases())


def run_cases(args, table, snapshots=None):
    (args.out/'scenarios').mkdir(parents=True)
    rows = {}
    for name, case in table.items():
        save(args.out/'scenarios'/(name+'.json'), case[1])
    for iteration in range(1,args.rounds+1):
        for name, case in table.items():
            if case[2] is not None and iteration > 1:
                continue
            row = exercise(args, name, case, f'{iteration}/{name}', (snapshots or {}).get(case[0]))
            if name in rows and rows[name] != row:
                raise RuntimeError(f'{name}: nondeterministic cold start {iteration}')
            rows[name] = row
        print('round', iteration, 'complete', flush=True)
    summary = dict(rounds=args.rounds, positive=sum(v[2] is None for v in table.values()),
                   negative=sum(v[2] is not None for v in table.values()), cases=rows)
    if args.review and read(args.review/'results.json') != summary:
        raise RuntimeError('summary differs from replay')
    save(args.out/'results.json', summary)
    print(f"{summary['positive']} positive, {summary['negative']} negative, replay checked")


if __name__ == '__main__':
    main()
