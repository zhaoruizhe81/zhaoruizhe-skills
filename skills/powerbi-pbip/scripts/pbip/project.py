from __future__ import annotations

import json
import uuid
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp

from .model import build_index, m_expression, qid, tmdl_table
from .spec import page_name
from .validation import validate
from .visuals import filters_payload, visual_json


SCHEMA_PAGE = ("https://developer.microsoft.com/json-schemas/fabric/item/report/"
               "definition/page/2.1.0/schema.json")
SCHEMA_PAGES = ("https://developer.microsoft.com/json-schemas/fabric/item/report/"
                "definition/pagesMetadata/1.0.0/schema.json")
SCHEMA_REPORT = ("https://developer.microsoft.com/json-schemas/fabric/item/report/"
                 "definition/report/1.2.0/schema.json")
SCHEMA_VERSION = ("https://developer.microsoft.com/json-schemas/fabric/item/report/"
                  "definition/versionMetadata/1.0.0/schema.json")
SCHEMA_PLATFORM = ("https://developer.microsoft.com/json-schemas/fabric/gitIntegration/"
                   "platformProperties/2.0.0/schema.json")


def w(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)
    path.write_text(text + ("" if text.endswith("\n") else "\n"), encoding="utf-8")


def build(spec: dict, out: Path) -> Path:
    errors, _ = validate(spec)
    if errors:
        raise ValueError('\n'.join(errors))
    return publish_validated(spec, out)


def publish_validated(spec: dict, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    work = Path(mkdtemp(dir=out, prefix='.pbipgen-'))
    staged = work / 'new'
    try:
        _render(spec, staged)
        _publish(staged, out, spec['name'])
    except BaseException:
        # 回滚本身也可能遇到文件锁或磁盘错误。此时保留尚未恢复的原件。
        backup = work / 'previous'
        if any(p.is_file() for p in backup.rglob('*')):
            raise OSError(f'回滚未完成，原文件保留在 {backup}')
        rmtree(work)
        raise
    rmtree(work)
    return out


def _publish(staged, out, name):
    # 只管理生成器拥有的文件，保留同目录其他项目、说明文档和 Desktop 缓存。
    files = {p.relative_to(staged) for p in staged.rglob('*') if p.is_file()}
    pages = out / f'{name}.Report/definition/pages'
    tables = out / f'{name}.SemanticModel/definition/tables'
    old = {p.relative_to(out) for p in (
        *pages.glob('*/page.json'), *pages.glob('*/visuals/*/visual.json'), *tables.glob('*.tmdl'))}
    for rel in files | old:
        if any((out / d).is_symlink() for d in (rel, *rel.parents) if d != Path('.')):
            raise ValueError(f'输出路径含符号链接 {rel}')
        if (out / rel).exists() and not (out / rel).is_file():
            raise ValueError(f'输出路径已被目录占用 {rel}')

    backup = staged.parent / 'previous'
    saved, written = [], []
    try:
        for rel in sorted(files | old):
            if (out / rel).exists():
                (backup / rel).parent.mkdir(parents=True, exist_ok=True)
                (out / rel).replace(backup / rel)
                saved.append(rel)
        for rel in sorted(files, key=lambda p: p.suffix == '.pbip'):
            (out / rel).parent.mkdir(parents=True, exist_ok=True)
            (staged / rel).replace(out / rel)
            written.append(rel)
    except BaseException:
        for rel in written:
            (out / rel).unlink()
        for rel in saved:
            (backup / rel).replace(out / rel)
        raise
    for rel in old - files:
        parent = (out / rel).parent
        while parent != pages and parent != tables:
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent


def _endpoint(side):
    return '.'.join("'" + side[key].replace("'", "''") + "'" for key in ('table', 'column'))


def _render(spec: dict, out: Path) -> None:
    name = spec["name"]
    out.mkdir(parents=True, exist_ok=True)
    rep = out / f"{name}.Report"
    sem = out / f"{name}.SemanticModel"
    idx = build_index(spec)

    w(out / f"{name}.pbip", {"version": "1.0", "artifacts": [{"report": {"path": f"{name}.Report"}}]})
    w(rep / ".platform", {"$schema": SCHEMA_PLATFORM,
                          "metadata": {"type": "Report", "displayName": name},
                          "config": {"version": "2.0", "logicalId": str(uuid.uuid4())}})
    w(rep / "definition.pbir", {"version": "4.0",
                                "datasetReference": {"byPath": {"path": f"../{name}.SemanticModel"}}})
    theme = spec.get("theme")
    base = {"name": theme or "CY24SU06", "reportVersionAtImport": "5.55"}
    base["type"] = "SharedResources"
    w(rep / "definition" / "report.json", {
        "$schema": SCHEMA_REPORT,
        "themeCollection": {"baseTheme": base},
        "layoutOptimization": "None",
        "settings": {"useStylableVisualContainerHeader": True,
                     "defaultDrillFilterOtherVisuals": True,
                     "allowChangeFilterTypes": True,
                     "useEnhancedTooltips": True,
                     "useDefaultAggregateDisplayName": True},
    })
    w(rep / "definition" / "version.json", {"$schema": SCHEMA_VERSION, "version": "2.0.0"})

    w(sem / ".platform", {"$schema": SCHEMA_PLATFORM,
                          "metadata": {"type": "SemanticModel", "displayName": name},
                          "config": {"version": "2.0", "logicalId": str(uuid.uuid4())}})
    w(sem / "definition.pbism", {"version": "4.1", "settings": {}})
    expr_lines = [m_expression(e) for e in spec.get('expressions', [])]
    model_tmdl = (f"model Model\n\tculture: {spec.get('culture', 'zh-CN')}\n"
                  "\tdefaultPowerBIDataSourceVersion: powerBI_V3\n")
    if expr_lines:
        model_tmdl += "\n" + "\n\n".join(expr_lines) + "\n"
    for ri, r in enumerate(spec.get("relationships") or []):
        rn = r.get("name") or f"rel{ri}"
        model_tmdl += (f"\nrelationship {qid(rn)}\n"
                       f"\tfromColumn: {_endpoint(r['from'])}\n"
                       f"\ttoColumn: {_endpoint(r['to'])}\n"
                       f"\tfromCardinality: many\n\ttoCardinality: one\n"
                       + ("\tisActive: false\n" if r.get("inactive") else ""))
    w(sem / "definition" / "model.tmdl", model_tmdl)
    for t in spec["tables"]:
        w(sem / "definition" / "tables" / f"{t['name']}.tmdl", tmdl_table(t))

    pages = spec['pages']
    order = [page_name(i, p) for i, p in enumerate(pages)]
    w(rep / "definition" / "pages" / "pages.json", {
        "$schema": SCHEMA_PAGES, "pageOrder": order, "activePageName": order[0]})

    for pi, p in enumerate(pages):
        pname = order[pi]
        page_obj = {
            "$schema": SCHEMA_PAGE, "name": pname,
            "displayName": p.get("display", f"第 {pi+1} 页"),
            "displayOption": "FitToPage",
            "height": p.get("height", 720), "width": p.get("width", 1280),
        }
        if p.get("filters"):
            page_obj["filterConfig"] = {"filters": filters_payload(p["filters"], pname, idx)}
        w(rep / "definition" / "pages" / pname / "page.json", page_obj)
        for z, v in enumerate(p.get("visuals", [])):
            w(rep / "definition" / "pages" / pname / "visuals" / v["name"] / "visual.json",
              visual_json(v, z, idx))
