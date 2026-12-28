"""从公开工程生成对照输入，并在仿真过程中单独给负载或滑台施加未告知伺服的力。"""

import argparse
import json
import math
from pathlib import Path

from planning import load
from robotics.coupled import Experiment
from robotics.project import encode, put

ROOT = Path(__file__).resolve().parent


def cases():
    straight = load(ROOT / 'crossing.json')
    del straight['servo']['online']
    yield 'straight', straight
    reverse = load(ROOT / 'crossing.json')
    reverse['physics']['gravity'][1] *= -1
    reverse['physics']['loads']['Part']['pose'][1] *= -1
    yield 'reverse', reverse
    stuck = load(ROOT / 'crossing.json')
    stuck['sensors']['U']['faults'][0]['steps'] = 60
    yield 'persistent', stuck
    short = load(ROOT / 'crossing.json')
    short['mechanism']['program']['Traverse'] = short['mechanism']['program']['Traverse'][:1]
    yield 'early', short
    jam = load(ROOT / 'crossing.json')
    jam['physics']['motors']['Rail']['limit'] = 0.001
    yield 'weak', jam
    blocked = load(ROOT / 'crossing.json')
    blocked['physics']['gravity'][1] = blocked['physics']['loads']['Part']['pose'][1] = 0
    blocked['mechanism']['assembly']['links'][1]['limits'] = [-0.005, 0.005]
    yield 'blocked', blocked
    idle = load(ROOT / 'follow.json')
    del idle['servo']['online']
    yield 'idle', idle


def pulse(newtons, *, rail=False, write=None):
    spec = load(ROOT / 'crossing.json')
    spec['sensors']['U']['faults'] = []
    spec['physics']['gravity'][1] = 0
    spec['physics']['loads']['Part']['pose'][1] = 0.078 if rail else 0
    exp = Experiment(spec, ROOT)
    joint, offset, start, end = ('Rail', 0, 100, 112) if rail else ('load/Part', 1, 290, 310)
    model, data = exp.plant.model, exp.plant.data
    dof = model.jnt_dofadr[model.joint(joint).id] + offset
    cross = []
    clearances = []

    def observe(raw):
        row = json.loads(raw)
        state = row['state']
        cross.append(state['q']['Cross'])
        clearances.append(math.dist(state['tools']['Tip'][:2], state['loads']['Part'][:2]) - 0.022)
        # 收到步末状态之后才选择下一步外力。未来力序列不进入工程、采样器或控制器。
        force = newtons if start <= exp.steps < end else 0
        data.qfrc_applied[dof] = force
        if write is not None:
            write(encode(dict(row, next_force=force)) + b'\n')

    result = exp.execute(observe)
    return dict(result, disturbance=dict(joint=joint, offset=offset, start=start, end=end, newtons=newtons),
                min_gap=min(clearances), cross_range=[min(cross), max(cross)], final=exp.state['q'])


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    for name, spec in cases():
        put(out / f'{name}.json', spec)
    for name, force, rail in [('positive', 0.126, False), ('negative', -0.126, False), ('brake', -18, True)]:
        trace = out / f'{name}.jsonl'
        with trace.open('xb') as fp:
            result = pulse(force, rail=rail, write=fp.write)
        with trace.open('rb') as fp:
            def replay(row):
                if fp.readline() != row:
                    raise ValueError(f'{name} 外力试验重放不符')

            if result != pulse(force, rail=rail, write=replay) or fp.read(1):
                raise ValueError(f'{name} 试验结果不符')
        put(out / f'{name}-result.json', dict(result, reproduced=True))
        print(name, result['ok'], result['cross_range'], result['min_gap'], result['first_unmet'])
        if not result['ok']:
            raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='新目录')
    run(parser.parse_args().out)
