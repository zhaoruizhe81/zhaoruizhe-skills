from __future__ import annotations

import json
from pathlib import Path


def page_name(i, page):
    if page.get('nameFromDisplay'):
        return page.get('display', f'第 {i + 1} 页')
    return page.get('name', f'p{i + 1}')


def _load_spec(path: str, **json_options) -> tuple[Path, dict]:
    sp = Path(path).resolve()
    spec = json.loads(sp.read_text(encoding="utf-8-sig"), **json_options)
    if not isinstance(spec, dict):
        raise ValueError('spec 顶层必须是 JSON 对象')

    # 兼容 v1 的扁平单表 spec：{table, csv, columns, measures, visuals, page}
    if "tables" not in spec and spec.get("table"):
        keys = ('csv', 'm', 'rows', 'columns', 'measures', 'calc', 'hierarchies', 'dataCategory')
        spec['tables'] = [dict({k: spec[k] for k in keys if k in spec}, name=spec['table'])]
        if "pages" not in spec:
            pg = spec.get("page") or {}
            if not isinstance(pg, dict):
                raise ValueError('page 必须是对象')
            spec['pages'] = [{'name': 'p1', 'display': '第 1 页', **pg,
                              'visuals': spec.get('visuals', pg.get('visuals', []))}]

    if not isinstance(spec.get('tables', []), list):
        raise ValueError('tables 必须是数组')
    for t in spec.get('tables', []):
        if not isinstance(t, dict):
            raise ValueError('tables 元素必须是对象')
        if isinstance(t.get('csv'), str) and t['csv']:
            t["csv"] = str((sp.parent / t["csv"]).resolve())
        if isinstance(t.get('m'), str):
            t["m"] = t["m"].replace("{DATA}", str((sp.parent / "data").resolve()))
    return sp, spec
