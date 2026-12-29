"""在全新目录生成三个各有一处错误的 PBIP，仅供验收对照。"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from scripts.pbip.project import build
from scripts.pbip.spec import _load_spec


def generate_controls(output):
    output.mkdir(parents=True, exist_ok=False)
    for key in ('finance', 'sales', 'multitable'):
        _, spec = _load_spec(ROOT / 'examples' / key / 'spec.json')
        if key == 'finance':
            debt = next(m for m in spec['tables'][0]['measures'] if m['name'] == '资产负债率')
            debt['dax'] = 'DIVIDE(SUM(Fin[总资产])-SUM(Fin[净资产]),SUM(Fin[总资产]))'
        if key == 'multitable':
            rels = spec['relationships']
            rels.remove(next(r for r in rels if r['name'] == 'rel_date'))
        directory = build(spec, output / key)
        if key == 'sales':
            # 生成器总是启用明细列，只在反例副本模拟手工关闭数量列。
            path = directory / 'SalesDemo.Report/definition/pages/p1/visuals/v5/visual.json'
            obj = json.loads(path.read_text(encoding='utf-8'))
            obj['visual']['query']['queryState']['Values']['projections'][2]['active'] = False
            path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='尚不存在的测试目录')
    generate_controls(parser.parse_args().output)
