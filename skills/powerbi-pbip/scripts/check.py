"""生成后的产物不变量校验。

`pbipgen.py gen` 负责「输入合法」，这里负责「产物没坏」——
专抓那些 Desktop 打开才暴露、或者干脆静默失败的问题。

用法:
    python3 scripts/check.py build/Demo
    python3 scripts/check.py            # 无参数时检查 examples 的默认产物

退出码非 0 表示有问题。
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

IDENT = re.compile(r"^[A-Za-z0-9_]+$")


def check(project: str) -> tuple[list[str], int]:
    p = pathlib.Path(project)
    fail: list[str] = []

    if not p.with_name(p.name + '.pbip').is_file():
        fail.append(f"{project}: 缺少 .pbip 入口文件")

    rep = p.with_name(p.name + ".Report")
    sem = p.with_name(p.name + ".SemanticModel")
    if not rep.exists():
        fail.append(f"{project}: 缺少 .Report 目录")
        return fail, 0
    if not sem.exists():
        fail.append(f"{project}: 缺少 .SemanticModel 目录")

    pages_file = rep / "definition" / "pages" / "pages.json"
    if not pages_file.exists():
        fail.append(f"{project}: 缺少 pages.json")
        return fail, 0

    pages = json.loads(pages_file.read_text(encoding="utf-8"))
    order = pages.get("pageOrder") or []
    if not order:
        fail.append(f"{project}: pages.json 的 pageOrder 为空（Desktop 会显示空白）")
    if pages.get('activePageName') not in order:
        fail.append(f"{project}: activePageName 不在 pageOrder 中")
    if len(set(order)) != len(order):
        fail.append(f'{project}: pageOrder 有重复页')
    for extra in pages_file.parent.glob('*/page.json'):
        if extra.parent.name not in order:
            fail.append(f'{project}: 存在未登记页面 {extra.parent.name}')
    for name in order:
        if not isinstance(name, str) or not IDENT.fullmatch(name) or len(name) > 50:
            fail.append(f"{project}: 页面内部名非 ASCII: {name!r}（导出会报 ActivePageN）")
            continue
        if not (rep / "definition" / "pages" / name / "page.json").exists():
            fail.append(f"{project}: 页面 {name!r} 有 pageOrder 但没有 page.json")

    # 模型：至少一张表，且分区有类型钉死
    tmdl_files = sorted((sem / "definition" / "tables").glob("*.tmdl")) if sem.exists() else []
    if not tmdl_files:
        fail.append(f"{project}: 没有任何表 tmdl")
    for tf in tmdl_files:
        txt = tf.read_text(encoding="utf-8")
        partition = re.search(r'(?m)^\tpartition .+ = m[ \t]*$', txt)
        if not partition:
            fail.append(f'{tf.name}: 缺 M partition')
            continue
        body = txt[partition.end():].split('\n\tannotation ', 1)[0]
        source = re.search(r'(?m)^\t\tsource\s*=\s*(\S[\s\S]*)', body)
        if not source:
            fail.append(f'{tf.name}: 缺少分区 source')
        # 仅检查内置 CSV 模板。自定义 M 可以在 Csv.Document 中直接声明表类型。
        elif ('Source = Csv.Document(' in source[1]
              and 'Promoted = Table.PromoteHeaders(Source,' in source[1]
              and 'Table.TransformColumnTypes(' not in source[1]):
            fail.append(f'{tf.name}: CSV 分区没有类型转换')

    visuals = sorted(pages_file.parent.glob('*/visuals/*/visual.json'))
    if not visuals:
        fail.append(f"{project}: 没有生成任何视觉对象")

    for vf in visuals:
        d = json.loads(pathlib.Path(vf).read_text(encoding="utf-8"))
        v = d.get("visual") or {}
        vtype = v.get("visualType")
        name = d.get("name")
        if name != vf.parent.name or len(vf.parent.name) > 50:
            fail.append(f'{vf}: 视觉名与目录不一致或过长')
        qs = (v.get("query") or {}).get("queryState") or {}

        if not vtype:
            fail.append(f"{name}: 缺 visualType")
        if "Legend" in qs:
            fail.append(f"{name}: 角色名 'Legend' 会被 Desktop 静默忽略（应该用 Series）")

        special = vtype in ("textbox", "shape", "image")
        if not special and not qs:
            fail.append(f"{name}: queryState 为空，视觉会是空白")
        if vtype == 'slicer':
            values = qs.get('Values', {}).get('projections', [])
            if not values or any('Column' not in item.get('field', {}) for item in values):
                fail.append(f'{name}: 切片器必须绑定纯列')

        if vtype == 'tableEx':
            container = qs.get('Values')
            values = container.get('projections') if isinstance(container, dict) else None
            if not isinstance(values, list) or not values:
                fail.append(f'{name}: tableEx 的 Values.projections 不能为空')
            elif any(not isinstance(item, dict) or item.get('active') is not True for item in values):
                fail.append(f'{name}: tableEx 的 Values.projections 每项 active 必须为 true')

        obj_title = (v.get("objects") or {}).get("title")
        if obj_title:
            fail.append(f"{name}: title 写在 visual.objects 里（不会被采纳，应写 visualContainerObjects）")

        vco_title = (v.get("visualContainerObjects") or {}).get("title")
        if vco_title:
            props = vco_title[0].get("properties") or {}
            for k in ("show", "text"):
                if k not in props:
                    fail.append(f"{name}: vco.title 缺 {k}")

    return fail, len(visuals)


def main() -> None:
    projects = sys.argv[1:] or ["build/finance/FinanceDemo", "build/sales/SalesDemo"]
    fail: list[str] = []
    for proj in projects:
        try:
            errs, n = check(proj)
        except (ValueError, OSError, TypeError, AttributeError, KeyError) as exc:
            fail.append(f'{proj}: 读取产物失败 {exc}')
            continue
        fail += errs
        print(f"{proj}: {n} visuals checked")
    if fail:
        print()
        print("\n".join(fail))
        raise SystemExit(1)
    print("all invariants OK")


if __name__ == "__main__":
    main()
