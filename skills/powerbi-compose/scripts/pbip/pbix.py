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

from .bindings import describe, read_bindings
from .desktop import run_desktop
from .differences import _changes
from .fingerprints import digest_stream, fingerprint
from .layout import check_layout
from .model import build_index
from .readback import check_bindings, unique_keys
from .repair import TITLE_FIELDS, _apply_patch_node, _wrap, _wrap_props, definition, difference, plan_visual
from .spec import _load_spec, page_name
from .visuals import lit, vco_title_props


def _zip_open(p):
    return zipfile.ZipFile(p)


def _is_visual_path(n: str) -> bool:
    return "/visuals/" in n and n.endswith("/visual.json")


def _page_name(path: str) -> str:
    match = re.search(r"(?:^|/)pages/([^/]+)/visuals/", path)
    return match.group(1) if match else "?"


def _qrefs_of(visual: dict) -> list[str]:
    rows, _ = read_bindings('?', '?', visual)
    return [f"{r['role']}={r['queryRef']}" for r in rows if r['queryRef']]


def _spec_visuals(spec):
    targets, pages = {}, set()
    for i, page in enumerate(spec['pages']):
        name = page_name(i, page)
        if name in pages:
            raise ValueError(f'spec 页面重复 {name}')
        pages.add(name)
        for visual in page.get('visuals', []):
            key = name, visual['name']
            if key in targets:
                raise ValueError(f'spec 视觉重复 {name}/{key[1]}')
            targets[key] = visual
    if not targets:
        raise ValueError('spec 没有可核对的视觉')
    return targets


def inspect_pbix(path: str, spec: str | Path | None = None) -> None:
    try:
        expected = _load_spec(spec)[1] if spec is not None else None
        with _zip_open(path) as z:
            _inspect_archive(path, z, expected)
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise ValueError(f'{path}: 视觉或规格解析失败 {exc}') from exc


def _inspect_archive(path, z, spec):
    names = z.namelist()
    dm = z.getinfo("DataModel").file_size if "DataModel" in names else 0
    print(f"file      : {path}")
    print(f"size      : {os.path.getsize(path)}")
    print('DataModel : ' + (f'{dm} bytes' if 'DataModel' in names else '缺失'))
    print('模型行数请在 Desktop 中查询，文件大小仅供参考。')
    print(f"entries   : {len(names)}")

    pages_meta = {}
    for n in names:
        if n.endswith("/pages/pages.json"):
            pages_meta = json.loads(z.read(n))
            break
    order = pages_meta.get("pageOrder") or []

    wanted = _spec_visuals(spec) if spec is not None else {}
    index = build_index(spec) if spec is not None else {}
    rows, errors, seen = [], [], set()
    layouts = defaultdict(dict)
    for info in z.infolist():
        n = info.filename
        if not _is_visual_path(n):
            continue
        try:
            d = json.loads(z.read(info), object_pairs_hook=unique_keys)
        except ValueError as exc:
            raise ValueError(f'{n}: {exc}') from exc
        v = d.get("visual") or {}
        page = _page_name(n)
        name = d.get('name') or '?'
        key = page, name
        layouts[page][name] = d
        where = f'{n} ({page}/{name})'
        if n != f'Report/definition/pages/{page}/visuals/{name}/visual.json':
            errors.append(f'{where}: 视觉内部名与 PBIR 路径不一致')
        if key in seen:
            errors.append(f'{where}: 视觉重复')
        seen.add(key)
        if spec is not None and key not in wanted:
            errors.append(f'{where}: 多余视觉')
        bindings = check_bindings(errors, where, page, name, v, wanted.get(key), index, native=True)
        if v.get('visualType') == 'tableEx' and any(b['active'] is None for b in bindings):
            print(f'[待验] {page}/{name} 原生表格省略 active，需核对实际可见列')
        vco = (v.get("visualContainerObjects") or {})
        title = ""
        try:
            title = vco["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"].strip("'")
        except Exception:
            title = ""
        rows.append((page, float((d.get("position") or {}).get("tabOrder") or 0),
                     name, v.get("visualType") or "?", title, bindings))

    def pidx(p):
        return order.index(p) if p in order else 99

    rows.sort(key=lambda r: (pidx(r[0]), r[1]))
    cur = None
    for page, tab, name, vtype, title, bindings in rows:
        if page != cur:
            print(f"\npage {page!r}")
            cur = page
        print(f"  [{int(tab):>2}] {name:<10} {vtype:<32} title={title!r}")
        for binding in bindings:
            print(f"        {describe(binding)}")
    for page, nodes in layouts.items():
        page_file = f'Report/definition/pages/{page}/page.json'
        if page_file not in names:
            print(f'[WARN] {page}: 缺 page.json，未检查布局')
            continue
        canvas = json.loads(z.read(page_file), object_pairs_hook=unique_keys)
        specs = {v: item for (p, v), item in wanted.items() if p == page}
        warnings = []
        check_layout(page, canvas.get('width'), canvas.get('height'), nodes, specs, errors, warnings)
        for issue in warnings:
            print(f'[WARN] {issue}')
    if spec is not None:
        errors.extend(f'缺失视觉 {p}/{v}' for p, v in sorted(wanted.keys() - seen))
        if errors:
            raise ValueError('\n'.join(errors))
        print(f'规格绑定核对通过（{len(rows)} 个视觉）')
    else:
        for error in errors:
            print(f'[WARN] {error}')


def _resolve_targets(z, targets, fallback, record):
    if len(z.namelist()) != len(set(z.namelist())):
        raise ValueError('PBIX 有重复归档路径')
    by_name = defaultdict(list)
    for info in z.infolist():
        if _is_visual_path(info.filename):
            data = definition(z.read(info))
            if not isinstance(data.get('name'), str) or not data['name']:
                raise ValueError(f"{info.filename} 缺少视觉 name")
            by_name[data["name"]].append((_page_name(info.filename), info))

    resolved, seen = {}, set()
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
        if info in seen:
            raise ValueError(f"重复指定视觉 {label!r}")
        seen.add(info)
        page = _page_name(info.filename)
        if page == '?' or not info.filename.endswith(f'/visuals/{name}/visual.json'):
            raise ValueError(f'{info.filename} 内部名与路径不一致')
        data = definition(z.read(info))
        try:
            after, changes = plan_visual(data, node, page, name)
        except ValueError as exc:
            raise ValueError(f"{info.filename} {exc}") from exc
        target = dict(page=page, visual=name, changes=changes)
        if data.get('position') != after.get('position'):
            page_path = f'Report/definition/pages/{page}/page.json'
            if page_path not in z.namelist():
                raise ValueError(f'无法核对画布尺寸，缺少 {page_path}')
            canvas = definition(z.read(page_path))
            errors, warnings = [], []
            check_layout(page, canvas.get('width'), canvas.get('height'), {name: after}, {}, errors, warnings)
            if errors:
                raise ValueError('\n'.join(errors))
            if warnings:
                target['warnings'] = warnings
        record['targets'].append(target)
        if any(changes.values()):
            resolved[info.filename] = after
    return resolved


def _write_archive(src, dst, changes):
    dst.comment = src.comment
    for info in src.infolist():
        # 写入会修改 ZipInfo，源条目仍需用于读取和校验。
        entry = copy(info)
        if info.filename in changes:
            data = changes[info.filename]
            dst.writestr(entry, json.dumps(data, ensure_ascii=False, indent=2))
        else:
            with src.open(info) as reader, dst.open(entry, "w") as writer:
                shutil.copyfileobj(reader, writer, 1024 * 1024)


def _verify_archive(src, check, changes):
    if check.namelist() != src.namelist():
        raise zipfile.BadZipFile("输出 PBIX 条目与源文件不一致")
    for old, new in zip(src.infolist(), check.infolist()):
        if old.filename not in changes and (old.file_size, old.CRC) != (new.file_size, new.CRC):
            raise zipfile.BadZipFile(f"原始条目内容发生变化 {old.filename}")
    bad = check.testzip()
    if bad is not None:
        raise zipfile.BadZipFile(f"输出 PBIX 校验失败 {bad}")


def _edit_project(report, src, edits):
    pending = set(edits)
    for path in report.glob('definition/pages/*/visuals/*/visual.json'):
        key = 'Report/' + path.relative_to(report).as_posix()
        if key in pending:
            if path.resolve() != path:
                raise ValueError(f'临时工程路径重定向 {key}')
            _check_definition(key, definition(src.read(key)), definition(path.read_bytes()))
            path.write_text(json.dumps(edits[key], ensure_ascii=False, indent=2), encoding='utf-8')
            pending.remove(key)
    if pending:
        raise ValueError(f'Desktop 工程缺少视觉 {list(pending)}')


def _native_patch(src, tmp, changes):
    project = tmp.with_suffix('.pbip')
    shutil.copyfile(src.filename, tmp)
    run_desktop(tmp, 'pbip')
    if 'DataModel' in src.namelist():
        cache = tmp.with_suffix('.SemanticModel') / '.pbi/cache.abf'
        if not cache.is_file() or not cache.stat().st_size:
            raise ValueError('Desktop 未保留模型缓存，已停止导出')
    _edit_project(tmp.with_suffix('.Report'), src, changes)
    tmp.unlink()
    run_desktop(project, 'pbix')
    with _zip_open(tmp) as check:
        if check.testzip() is not None:
            raise zipfile.BadZipFile('Desktop 导出的文件校验失败')
        if 'DataModel' in src.namelist() and (
                'DataModel' not in check.namelist() or not check.getinfo('DataModel').file_size):
            raise ValueError('Desktop 导出后缺少模型')
    run_desktop(tmp, 'verify')


def _check_definition(path, expected, actual):
    if _is_visual_path(path):
        diff = difference(expected, actual, _page_name(path), expected['name'])
    else:
        diff = _changes(expected, actual, prefix=(path,))
    for entries in diff.values():
        if entries:
            raise ValueError(f"报表回读不符 {entries[0]['path']}")


def _verify_definitions(src, check, changes):
    """对照预览的最终值，任何额外的报表定义或资源变化都停止发布。"""
    def members(z):
        names = z.namelist()
        if len(names) != len(set(names)):
            raise ValueError('PBIX 有重复归档路径')
        return {p for p in names if not p.endswith('/') and (p.startswith('Report/') or _is_visual_path(p))}

    old, new = members(src), members(check)
    if old != new:
        raise ValueError(f'报表文件增减 {sorted(old ^ new)}')
    for path in sorted(old):
        if (path.startswith('Report/definition/') and path.endswith('.json')) or path in changes:
            expected = changes[path] if path in changes else definition(src.read(path))
            _check_definition(path, expected, definition(check.read(path)))
        else:
            with src.open(path) as left, check.open(path) as right:
                if digest_stream(left) != digest_stream(right):
                    raise ValueError(f'报表资源变化 {path}')
    if not all('DataModel' in z.namelist() and z.getinfo('DataModel').file_size for z in (src, check)):
        return 'unknown'
    with src.open('DataModel') as left, check.open('DataModel') as right:
        return 'binaryEqual' if digest_stream(left) == digest_stream(right) else 'binaryChanged'


def _new_file(path):
    if path.exists() or path.is_symlink():
        raise ValueError(f'路径已存在，请使用新文件 {path}')
    if not path.parent.is_dir():
        raise ValueError(f'目标目录不存在 {path.parent}')


def _publish(tmp, out, report, record):
    if report is None:  # 兼容 Python 接口的原子替换行为。
        os.replace(tmp, out)
        return
    with tempfile.TemporaryDirectory(dir=report.parent, prefix='pbip-log-') as folder:
        staged = Path(folder) / 'changes.json'
        staged.write_text(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
        # 先落记录，最后发布成品。两个目标均不得替换执行期间出现的文件。
        report.hardlink_to(staged)
        try:
            out.hardlink_to(tmp)
        except BaseException:
            if report.exists() and report.samefile(staged):
                report.unlink()
            raise


def _rewrite(in_pbix, out_pbix, targets, fallback=(), *, preview=False, report=None,
             expect_sha256=None, inputs=None, checks=None):
    source, out = Path(in_pbix), Path(out_pbix)
    if out.exists() and out.samefile(in_pbix):
        raise ValueError("输入和输出 PBIX 指向同一文件")
    if not targets:
        raise ValueError("未指定任何要修改的视觉")
    if report is not None:
        _new_file(out)
        _new_file(report)
        if report.resolve() == out.resolve():
            raise ValueError('变更记录与输出 PBIX 路径冲突')
    identity = fingerprint(source)
    if expect_sha256 is not None and identity['sha256'] != expect_sha256.lower():
        raise ValueError('输入 PBIX 指纹与预期不符，请重新预览')
    record = dict(schemaVersion=1, preview=preview, source=str(source.resolve()),
                  output=str(out.resolve()), files={'source': identity}, targets=[])
    for key, (path, stamp) in (inputs or {}).items():
        record['files'][key] = stamp
    with _zip_open(source) as src:
        changes = _resolve_targets(src, targets, fallback, record)
        native = bool({'Version', 'SecurityBindings', '[Content_Types].xml'} & set(src.namelist()))
        record.update(changed=len(changes), desktopRequired=bool(native and changes) or checks is not None)
        if preview:
            return record
        with tempfile.TemporaryDirectory(dir=out.parent, prefix='pbip-') as folder:
            tmp = Path(folder).resolve() / (Path(folder).name + '.pbix')
            if not changes:
                shutil.copyfile(source, tmp)
            elif native:
                _native_patch(src, tmp, changes)
            else:
                # 仅供没有 Desktop 容器元数据的普通 PBIR 归档使用。
                with zipfile.ZipFile(tmp, 'w') as dst:
                    _write_archive(src, dst, changes)
            with _zip_open(tmp) as check:
                if not native or not changes:
                    _verify_archive(src, check, changes)
                record['modelComparison'] = _verify_definitions(src, check, changes)
            result = fingerprint(tmp)
            if not changes and result != identity:
                raise ValueError('无变化副本未保留原始字节')
            if checks is not None:
                from .verify import verify_model
                verification = verify_model(tmp, checks)
                if not verification['passed'] or verification['files']['pbix'] != result:
                    failed = [q['name'] for q in verification['checks'] if not q['passed']]
                    raise ValueError(f"返修后验收未通过 {verification.get('error') or failed or verification.get('summary')}")
                record['verification'] = verification
            if fingerprint(source) != identity or any(fingerprint(path) != stamp for path, stamp in (inputs or {}).values()):
                raise ValueError('返修期间输入变化，请重新预览')
            record['files']['output'] = result
            record['definitionsVerified'] = True
            _publish(tmp, out, report, record)
    return record


def _patch_targets(patch):
    if not isinstance(patch, dict):
        raise ValueError("patch 必须是对象")
    targets = {}
    for key, node in patch.items():
        if not isinstance(key, str) or not re.fullmatch(r"[^/]+(?:/[^/]+)?", key):
            raise ValueError(f"无效的视觉键 {key!r}，请使用 visual 或 page/visual")
        page, _, name = key.rpartition("/")
        targets[page or None, name] = node
    return targets


def patch_pbix(in_pbix: str, out_pbix: str, patch: dict) -> None:
    _rewrite(in_pbix, out_pbix, _patch_targets(patch))


def _titles(spec, *, explicit=False):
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
            if v.get('title'):
                titles[page, name] = {k: v[k] for k in TITLE_FIELDS if k in v} if explicit else vco_title_props(v)
    return titles, counts


def title_from_spec(spec: dict) -> dict:
    """唯一视觉沿用 name 键，跨页重名使用 page/visual。"""
    titles, counts = _titles(spec)
    return {name if counts[name] == 1 else f"{page}/{name}": props
            for (page, name), props in titles.items()}


def _title_targets(spec):
    targets, counts = _titles(spec, explicit=True)
    return targets, {name for name, count in counts.items() if count == 1}


def patch_titles(in_pbix: str, spec: dict, out_pbix: str) -> list[str]:
    """按 spec 校准标题，返回实际发生变化的视觉名。"""
    record = _rewrite(in_pbix, out_pbix, *_title_targets(spec))
    return [t['visual'] for t in record['targets'] if any(t['changes'].values())]


def repair_file(cmd, pbix, out, config, *, preview=False, report=None, expect_sha256=None, checks=None):
    inputs = {'config': (config, fingerprint(config))}
    if out.suffix.lower() != '.pbix':
        raise ValueError('输出文件应为 .pbix')
    if cmd == 'title':
        targets, _ = _title_targets(_load_spec(config, object_pairs_hook=unique_keys)[1])
    else:
        targets = _patch_targets(definition(config.read_bytes()))
    if checks is not None:
        from .verify import _prepare
        inputs['checks'] = (checks, fingerprint(checks))
        before = {'files': {}}
        paths, _, plan = _prepare(before, pbix, checks, None, None)
        if any(r['required'] and r['type'] == 'interaction' for r in plan):
            raise ValueError('返修前置验收不接受必验交互，请另用 verify 采集新文件的操作记录')
        for key, path in paths.items():
            if key not in ('pbix', 'checks'):
                inputs[key] = (path, before['files'][key])
    return _rewrite(pbix, out, targets, preview=preview, report=report or Path(str(out) + '.changes.json'),
                    expect_sha256=expect_sha256, inputs=inputs, checks=checks)
