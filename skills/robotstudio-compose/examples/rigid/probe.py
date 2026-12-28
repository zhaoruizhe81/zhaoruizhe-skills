"""五组恒力试验。保留实际输入、独立 MJCF 和每个物理步的测量值。"""

import argparse
import json
from pathlib import Path

import mujoco
from planning import load
from robotics.assembly import Assembly
from robotics.rigid import Plant


def encode(row):
    return json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n'


def run(case, out):
    sample = 'tripod' if case in ('tripod', 'slip') else 'bench'
    plan = load(Path(__file__).with_name(sample + '.json'))
    if case == 'slip':
        plan['physics']['loads']['Slug']['friction'] = 0.02
    if case == 'collision':
        plan['obstacles'][0]['pose'][0] = 0.33
    if case == 'overload':
        plan['physics']['motors']['Turn']['limit'] = 2
    plant = Plant(Assembly(plan['assembly']), plan['obstacles'], plan['physics'])
    out.mkdir(parents=True, exist_ok=False)
    (out / 'input.json').write_text(encode(plan), encoding='utf-8')
    (out / 'model.xml').write_text(plant.xml, encoding='utf-8')
    state = plant.state()
    with (out / 'trace.jsonl').open('x', encoding='utf-8') as trace:
        trace.write(encode(state))
        for _ in range(plan['steps']):
            if state['failure']:
                break
            state = plant.step(plan['efforts'])
            trace.write(encode(state))
    result = dict(case=case, mujoco=mujoco.__version__, t=state['t'], failure=state['failure'],
                  loads=state['loads'], q=state['q'], force=state['force'])
    if sample == 'tripod':
        result['lift'] = state['loads']['Slug'][2] - plan['physics']['loads']['Slug']['pose'][2]
        result['friction_z'] = sum((1 if c['b'] == 'Slug' else -1) * c['friction'][2]
                                   for c in state['contacts'] if 'Slug' in (c['a'], c['b']))
    (out / 'result.json').write_text(encode(result), encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=('tripod', 'slip', 'bench', 'collision', 'overload'))
    parser.add_argument('out', type=Path, help='本次试验的新目录')
    args = parser.parse_args()
    result = run(args.case, args.out)
    print(encode(result), end='')
    raise SystemExit(int(result['failure'] is not None))
