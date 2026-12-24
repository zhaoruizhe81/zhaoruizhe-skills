"""在无库机器上用三份四键八灯快照复验命令、负载诊断、图层和改版差异。"""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proteus_compose import cli
from proteus_compose.pipeline import digest, dump
from proteus_compose.snapshots import read_json


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def run(*args, expected=0):
    with redirect_stdout(StringIO()) as text:
        code = cli.main(list(map(str, args)))
    report = json.loads(text.getvalue())
    require(code == expected, f'{args}: 退出 {code}，{report.get("error")}')
    require(report['checks']['erc']['status'] == 'untested', '离线命令写入了原生 ERC 结论')
    return report


def check_overlay(clean, marked, issues):
    base, full = ET.parse(clean).getroot(), ET.parse(marked).getroot()
    overlay = full.find("*[@id='erc']")
    require(overlay is not None, '缺少诊断图层')
    tips = {p.get('data-pin'): (p.get('x2'), p.get('y2')) for p in base.iter() if p.get('data-pin')}
    markers = {g.get('data-endpoint'): (g.find('{*}circle').get('cx'), g.find('{*}circle').get('cy'))
               for g in overlay}
    require(markers == {p: tips[p] for issue in issues for p in issue['pins']}, '标记和端口不一致')
    full.remove(overlay)
    ET.indent(full, space='  ')
    require(ET.tostring(base) == ET.tostring(full), '诊断图层改变底图')
    return len(markers)


def accept(source, out):
    records = {}
    built = read_json(source / 'acceptance.json')
    require(built['exitCode'] == 0 and not built['errors'], '三次构建尚未通过')
    for case in ('220', '330', 'repeat'):
        revised = case == '330'
        manifest = source / '330/input/manifest.json' if revised else ROOT / 'examples/e1_key/manifest.json'
        folder = out / case
        inputs = {k: source / case / f'e1_key.{k}.json' for k in ('electrical', 'scene')}
        require({k: digest(v) for k, v in inputs.items()} == built['runs'][case]['snapshots'],
                f'{case} 快照与构建报告不一致')
        erc, svg, marked = (folder / f'e1_key.{ext}' for ext in ('erc.json', 'svg', 'marked.svg'))
        report = run('check', inputs['electrical'], '--manifest', manifest, '-o', erc)['offlineErc']
        counts = Counter(i['rule'] for i in report['issues'])
        expected = {'LOAD.PORT': 1} if revised else {'LOAD.PORT': 1, 'LOAD.LED': 8, 'LOAD.PIN': 8, 'LOAD.CHIP': 1}
        require(report['status'] == 'pass' and counts == expected, f'{case} 诊断不符 {counts}')
        args = ('render', inputs['scene'], '--manifest', manifest)
        geometry = run(*args, '-o', svg)['geometry']
        annotated = run(*args, '--erc', erc, '-o', marked)['geometry']
        require(not geometry['warnings'] and not annotated['unplacedIssues'], f'{case} 几何告警 {geometry}')
        n = check_overlay(svg, marked, report['issues'])
        require(n == annotated['markers'], f'{case} 诊断标记数不符')
        parts = {g.get('data-ref'): g.get('data-device') for g in ET.parse(svg).iter() if g.get('data-ref')}
        scene = read_json(inputs['scene'])
        require(parts == {r: c['device'] for r, c in scene['components'].items()}, f'{case} 位号或型号不符')
        records[case] = dict(designId=report['designId'], warnings=counts, geometry=geometry, markers=n,
                             loads=report['loads']['scenarios'], files={p.name: digest(p) for p in (erc, svg, marked)})
    require(records['220'] == records['repeat'], '重复构建结果不一致')
    before, after = [out / case / 'e1_key.svg' for case in ('220', '330')]
    base = ET.parse(before)
    changes = []
    for g in base.iter():
        if not g.get('data-ref'):
            continue
        for label in g.findall("*[@data-role='value']"):
            if label.text == '220 Ω':
                label.text = '330 Ω'
                changes.append(g.get('data-ref'))
    require(changes == [f'R{i}' for i in range(1, 9)] and ET.tostring(base.getroot()) == ET.tostring(ET.parse(after).getroot()),
            '阻值改版影响了其他图元')
    mixed = out / 'different-version.svg'
    rejection = run('render', source / '330/e1_key.scene.json', '--erc', out / '220/e1_key.erc.json',
                    '-o', mixed, expected=1)
    require('不同版' in rejection['error'] and not mixed.exists(), '跨版本标注未被拦截')
    return dict(runs=records, changedLabels=changes, repeatIdentical=True, mixedVersionsRejected=True,
                overlayPreservesBase=True, markerPositionsMatch=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='accept_e1.py --snapshots 的输出目录')
    parser.add_argument('-o', '--out', type=Path, required=True, help='新的复验目录')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    result = accept(args.source, args.out)
    dump(args.out / 'results.json', result)
    print(args.out / 'results.json')


if __name__ == '__main__':
    main()
