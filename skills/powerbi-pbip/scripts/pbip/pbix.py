from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import zipfile
from collections import Counter, defaultdict
from copy import copy
from pathlib import Path

from .visuals import lit, vco_title_props


def _zip_open(p):
    return zipfile.ZipFile(p)


def _is_visual_path(n: str) -> bool:
    return "/visuals/" in n and n.endswith("/visual.json")


def _page_name(path: str) -> str:
    match = re.search(r"(?:^|/)pages/([^/]+)/visuals/", path)
    return match.group(1) if match else "?"


def _qrefs_of(visual: dict) -> list[str]:
    out = []
    qs = (visual.get("query") or {}).get("queryState") or {}
    for role, val in qs.items():
        for pr in val.get("projections") or []:
            q = pr.get("queryRef")
            if q:
                out.append(f"{role}={q}")
    return out


def inspect_pbix(path: str) -> None:
    with _zip_open(path) as z:
        _inspect_archive(path, z)


def _inspect_archive(path, z):
    names = z.namelist()
    dm = z.getinfo("DataModel").file_size if "DataModel" in names else 0
    print(f"file      : {path}")
    print(f"size      : {os.path.getsize(path)}")
    print(f"DataModel : {dm}  ({'空表/极小' if dm < 20000 else '含数据'})")
    print(f"entries   : {len(names)}")

    pages_meta = {}
    for n in names:
        if n.endswith("/pages/pages.json"):
            pages_meta = json.loads(z.read(n))
            break
    order = pages_meta.get("pageOrder") or []

    rows = []
    for n in names:
        if not _is_visual_path(n):
            continue
        d = json.loads(z.read(n))
        v = d.get("visual") or {}
        page = _page_name(n)
        vco = (v.get("visualContainerObjects") or {})
        title = ""
        try:
            title = vco["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"].strip("'")
        except Exception:
            title = ""
        rows.append((page, float((d.get("position") or {}).get("tabOrder") or 0),
                     d.get("name") or "?", v.get("visualType") or "?", title, _qrefs_of(v)))

    def pidx(p):
        return order.index(p) if p in order else 99

    rows.sort(key=lambda r: (pidx(r[0]), r[1]))
    cur = None
    for page, tab, name, vtype, title, qr in rows:
        if page != cur:
            print(f"\npage {page!r}")
            cur = page
        print(f"  [{int(tab):>2}] {name:<10} {vtype:<32} title={title!r}")
        for q in qr:
            print(f"        {q}")


def _wrap(x):
    """把 patch.json 里的裸值包成 PBIR Literal。"""
    if isinstance(x, bool):
        return lit("true" if x else "false")
    if isinstance(x, str):
        if re.fullmatch(r"\d+(\.\d+)?[DL]", x):
            return lit(x)
        if x.startswith("'"):
            return lit(x)
        return lit("'" + x.replace("'", "''") + "'")
    if isinstance(x, (int, float)):
        return lit(str(x))
    return x


def _wrap_props(props: dict) -> dict:
    return {k: _wrap(v) for k, v in props.items()}


def _merge_format(current, items, label):
    if not isinstance(items, list) or not items or not isinstance(current, list):
        raise ValueError(f"{label} 需要非空数组")
    for i, item in enumerate(items):
        if not isinstance(item, dict) or not isinstance(item.get("properties"), dict):
            raise ValueError(f"{label}[{i}] 需要 properties 对象")
        unknown = item.keys() - {"properties"}
        if unknown:
            raise ValueError(f"{label}[{i}] 不支持的键 {sorted(unknown)}")
        # 按序合并，保留原 selector、其他属性及未指定的格式项。
        if i == len(current):
            current.append({})
        if not isinstance(current[i], dict) or not isinstance(current[i].get("properties", {}), dict):
            raise ValueError(f"原视觉的 {label}[{i}] 格式错误")
        current[i].setdefault("properties", {}).update(_wrap_props(item["properties"]))


def _apply_patch_node(visual: dict, spec_node: dict) -> None:
    if not isinstance(spec_node, dict) or not spec_node:
        raise ValueError("补丁必须是非空对象")
    unknown = spec_node.keys() - {"objects", "vco", "sort"}
    if unknown:
        raise ValueError(f"不支持的补丁键 {sorted(unknown)}")
    for key, target in (("objects", "objects"), ("vco", "visualContainerObjects")):
        if key not in spec_node:
            continue
        block = spec_node[key]
        if not isinstance(block, dict) or not block:
            raise ValueError(f"{key} 必须是非空对象")
        cur = visual.setdefault(target, {})
        if not isinstance(cur, dict):
            raise ValueError(f"原视觉的 {target} 格式错误")
        for obj_name, items in block.items():
            _merge_format(cur.setdefault(obj_name, []), items, f"{key}.{obj_name}")
    if "sort" in spec_node:
        query = visual.setdefault("query", {})
        if not isinstance(query, dict) or not isinstance(spec_node["sort"], dict):
            raise ValueError("query 和 sort 必须是对象")
        query["sortDefinition"] = spec_node["sort"]


def _resolve_targets(z, targets, fallback):
    by_name = defaultdict(list)
    for info in z.infolist():
        if _is_visual_path(info.filename):
            data = json.loads(z.read(info))
            if not isinstance(data, dict) or not isinstance(data.get("name"), str):
                raise ValueError(f"{info.filename} 缺少视觉 name")
            by_name[data["name"]].append((_page_name(info.filename), info))

    resolved = {}
    for (page, name), node in targets.items():
        label = f"{page}/{name}" if page else name
        candidates = by_name[name]
        matches = [info for p, info in candidates if page is None or p == page]
        if not matches and name in fallback:
            matches = [info for _, info in candidates]
        if not matches:
            raise ValueError(f"未匹配到视觉 {label!r}")
        if len(matches) != 1:
            raise ValueError(f"视觉 {label!r} 有歧义，请用 page/visual 唯一指定")
        info = matches[0]
        if info in resolved:
            raise ValueError(f"重复指定视觉 {label!r}")
        data = json.loads(z.read(info))
        if not isinstance(data.get("visual"), dict):
            raise ValueError(f"{info.filename} 缺少 visual 对象")
        try:
            _apply_patch_node(data["visual"], node)
        except ValueError as exc:
            raise ValueError(f"{info.filename} {exc}") from exc
        resolved[info] = (name, json.dumps(data, ensure_ascii=False, indent=2))
    return resolved


def _write_archive(src, dst, changes):
    dst.comment = src.comment
    done = []
    for info in src.infolist():
        # 写入会修改 ZipInfo，源条目仍需用于读取和校验。
        entry = copy(info)
        if info in changes:
            name, data = changes[info]
            dst.writestr(entry, data)
            done.append(name)
        else:
            with src.open(info) as reader, dst.open(entry, "w") as writer:
                shutil.copyfileobj(reader, writer, 1024 * 1024)
    return done


def _verify_archive(src, check, changes):
    if check.namelist() != src.namelist():
        raise zipfile.BadZipFile("输出 PBIX 条目与源文件不一致")
    for old, new in zip(src.infolist(), check.infolist()):
        if old not in changes and (old.file_size, old.CRC) != (new.file_size, new.CRC):
            raise zipfile.BadZipFile(f"原始条目内容发生变化 {old.filename}")
    bad = check.testzip()
    if bad is not None:
        raise zipfile.BadZipFile(f"输出 PBIX 校验失败 {bad}")


def _rewrite(in_pbix, out_pbix, targets, fallback=()):
    out = Path(out_pbix)
    if out.exists() and out.samefile(in_pbix):
        raise ValueError("输入和输出 PBIX 指向同一文件")
    if not targets:
        raise ValueError("未指定任何要修改的视觉")

    tmp = None
    try:
        with _zip_open(in_pbix) as src:
            changes = _resolve_targets(src, targets, fallback)
            with tempfile.NamedTemporaryFile(dir=out.parent, delete=False) as f:
                tmp = Path(f.name)
                with zipfile.ZipFile(f, "w") as dst:
                    done = _write_archive(src, dst, changes)
            with _zip_open(tmp) as check:
                _verify_archive(src, check, changes)
        os.replace(tmp, out)
        tmp = None
        return done
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def patch_pbix(in_pbix: str, out_pbix: str, patch: dict) -> None:
    if not isinstance(patch, dict):
        raise ValueError("patch 必须是对象")
    targets = {}
    for key, node in patch.items():
        if not isinstance(key, str) or not re.fullmatch(r"[^/]+(?:/[^/]+)?", key):
            raise ValueError(f"无效的视觉键 {key!r}，请使用 visual 或 page/visual")
        page, _, name = key.rpartition("/")
        targets[page or None, name] = node
    _rewrite(in_pbix, out_pbix, targets)


def _titles(spec):
    if not isinstance(spec, dict):
        raise ValueError("标题 spec 必须是对象")
    titles = {}
    counts = Counter()
    pages = spec.get("pages")
    if not pages:
        page = spec.get("page") or {}
        if not isinstance(page, dict):
            raise ValueError("page 必须是对象")
        pages = [dict(page, visuals=spec.get("visuals", []))]
    if not isinstance(pages, list):
        raise ValueError("pages 必须是数组")
    seen = set()
    for i, p in enumerate(pages, 1):
        if not isinstance(p, dict) or not isinstance(p.get("visuals", []), list):
            raise ValueError(f"第 {i} 页需要 visuals 数组")
        page = p.get("display", f"第 {i} 页") if p.get("nameFromDisplay") else p.get("name", f"p{i}")
        if not isinstance(page, str) or not page:
            raise ValueError(f"第 {i} 页缺少页面 name")
        for v in p.get("visuals") or []:
            name = v.get("name") if isinstance(v, dict) else None
            if not isinstance(name, str) or not name:
                raise ValueError(f"{page} 缺少视觉 name")
            if (page, name) in seen:
                raise ValueError(f"标题重复指定视觉 {page}/{name}")
            seen.add((page, name))
            counts[name] += 1
            props = vco_title_props(v)
            if props:
                titles[page, name] = props
    return titles, counts


def title_from_spec(spec: dict) -> dict:
    """唯一视觉沿用 name 键，跨页重名使用 page/visual。"""
    titles, counts = _titles(spec)
    return {name if counts[name] == 1 else f"{page}/{name}": props
            for (page, name), props in titles.items()}


def patch_titles(in_pbix: str, spec: dict, out_pbix: str) -> list[str]:
    """把 spec 里的 title 重新注入导出后的 pbix（Desktop 导出会丢 title）。"""
    titles, counts = _titles(spec)
    targets = {key: {"vco": {"title": [{"properties": props}]}} for key, props in titles.items()}
    return _rewrite(in_pbix, out_pbix, targets, {name for name, count in counts.items() if count == 1})
