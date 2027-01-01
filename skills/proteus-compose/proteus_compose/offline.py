"""Export on a machine with libraries. Check and render with stdlib alone."""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import tempfile
from xml.etree import ElementTree

from .evidence_io import digest, fingerprint
from .validation import read_snapshot_json
from . import pipeline as p, snapshots as s
from .manifest import load_manifest


def export(args, report, sch, elec):
    dest = args.output.absolute()
    if os.path.lexists(dest):
        raise ValueError(f'请指定新快照目录 {dest}')
    if not args.electrical_only:
        p.check(report, 'route', sch.layout_and_route)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / 'stage'
        stage.mkdir()
        paths = s.write_pair(stage / (sch.name + '.pdsprj'),
                             elec, sch, electrical_only=args.electrical_only)
        report['artifacts'] = {file.name: digest(file) for file in paths}
        p.check(report, 'publish', lambda: stage.rename(dest))
    report['published'] = [str(dest / path.name) for path in paths]


def _write(path, content, report):
    path = path.absolute()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open('x', encoding='utf-8', newline='\n') as f:
            try:
                f.write(content)
                f.flush()
            except BaseException:
                f.close()
                path.unlink(missing_ok=True)
                raise
    except FileExistsError:
        raise ValueError(f'目标已存在，请另选文件 {path}') from None
    report['artifacts'] = {path.name: digest(path)}
    report['published'] = [str(path)]


def consume(args, report):
    expected = load_manifest(args.manifest) if args.manifest is not None else None
    kind = 'electrical' if args.command == 'check' else 'scene'
    doc = p.check(report, 'snapshot', lambda: s.load(args.snapshot, kind, expected))
    report['inputs'].update(doc['inputs'], snapshot=doc['digest'])
    report['designId'] = doc['designId']
    report['manifestCompared'] = expected is not None
    if kind == 'electrical':
        from .erc import check
        if args.output and not args.output.name.lower().endswith('.erc.json'):
            raise ValueError('离线 ERC 输出文件名应以 .erc.json 结尾')
        waivers = read_snapshot_json(args.waivers) if args.waivers else []
        if not isinstance(waivers, list):
            raise ValueError('豁免文件应为数组')
        result = check(doc, waivers)
        erc = s.seal('erc', designId=doc['designId'], electricalDigest=doc['digest'],
                     waiversDigest=fingerprint(waivers), **result)
        report['offlineErc'] = erc
        counts = Counter(i['severity'] for i in erc['issues'] if not i['waived'])
        report['checks']['offlineErc'] = dict(status=erc['status'], active=dict(counts),
                                              reason='仅离线规则，详见 offlineErc')
        if args.output:
            text = json.dumps(erc, indent=2, ensure_ascii=False, sort_keys=True) + '\n'
            p.check(report, 'publish', lambda: _write(args.output, text, report))
        return {'pass': 0, 'fail': 1, 'untested': 3}[erc['status']]

    from .svg import render
    if args.output.suffix.lower() != '.svg':
        raise ValueError('渲染目标应为 .svg 文件')
    issues = None
    if args.erc:
        erc = s.load(args.erc, 'erc')
        if erc['designId'] != doc['designId'] or erc['electricalDigest'] != doc['electricalDigest']:
            raise ValueError('离线 ERC 与布线场景不同版，已停止叠加')
        report['inputs']['erc'] = erc['digest']
        issues = [i for i in erc['issues'] if not i.get('waived') and i['severity'] != 'info']
    svg, geometry = p.check(report, 'render', lambda: render(doc, issues))
    if ElementTree.fromstring(svg).tag != '{http://www.w3.org/2000/svg}svg':
        raise ValueError('输出缺少 SVG 根元素')
    report['geometry'] = geometry
    p.check(report, 'publish', lambda: _write(args.output, svg, report))
