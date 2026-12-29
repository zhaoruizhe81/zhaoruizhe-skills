"""只在副本中迁移能与规格逐字对应的 CSV 分区。"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from .fingerprints import digest_file
from .model import _m_text, partition_source
from .native import folders
from .package_io import relative
from .project import publish_validated
from .publish import _kind, _previous, publish
from .readback import _json, check
from .spec import _load_spec
from .tmdl_reader import read_table
from .validation import _name, validate


FILE_CALL = re.compile(r'File\.Contents\s*\(\s*"((?:[^"]|"")*)"\s*\)', re.I)


def data_files(spec):
    raw = _json(spec)
    tables = raw.get('tables', [raw])
    if not isinstance(tables, list) or not all(isinstance(t, dict) for t in tables):
        raise ValueError('规格中的 tables 无效')
    result = {}
    for t in tables:
        if not t.get('csv'):
            continue
        name = relative(t['csv'])
        if not name.lower().endswith('.csv'):
            raise ValueError(f'仅分发 spec 同目录及下级目录的相对 CSV 路径 {name}')
        table = t['table'] if 'tables' not in raw and 'table' in t else t.get('name')
        result.setdefault(name, []).append(_name(table, '表', path=True))
    return result


def project_files(entry):
    """仅选择入口实际引用的 PBIR/TMDL 工程。"""
    entry = entry.parent.resolve() / entry.name
    root, name = entry.parent, _name(entry.stem, '项目', path=True)
    if entry.suffix != '.pbip' or _kind(entry) != 'file':
        raise ValueError(f'需要 .pbip 工程入口 {entry}')
    if _kind(root / f'.pbipgen-{name}.work'):
        raise ValueError('工程正在生成或存在未完成的发布')
    files = {entry.name: entry}
    for base, descriptor in zip(folders(entry), ('definition.pbir','definition.pbism')):
        suffix = base.suffix[1:]
        if _kind(base) != 'dir':
            raise ValueError(f'缺少 {base.name}')
        for path in (base / '.platform', base / descriptor):
            if _kind(path) == 'file':
                files[path.relative_to(root).as_posix()] = path
        for part in ('definition', 'StaticResources'):
            folder = base / part
            if _kind(folder) != 'dir':
                continue
            for path in sorted(folder.rglob('*')):
                rel = path.relative_to(root).as_posix()
                if any(p.lower() == '.pbi' or p.endswith('.work') for p in path.relative_to(folder).parts):
                    continue
                if _kind(path) != 'file':
                    continue
                if part == 'definition':
                    if suffix == 'Report' and path.name not in {
                            'report.json', 'version.json', 'pages.json', 'page.json', 'visual.json',
                            'bookmarks.json', 'reportExtensions.json'} and not path.name.endswith('.bookmark.json'):
                        continue
                    if suffix == 'SemanticModel' and path.suffix != '.tmdl':
                        continue
                elif path.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.webp', '.json'):
                    continue
                if path.name.lower() in ('credentials.json', 'secrets.json', 'localsettings.json'):
                    continue
                files[rel] = path
    manifest = f'.{name}.pbipgen.json'
    if _kind(root / manifest):
        old, _ = _previous(root, name, manifest)
        if all(k in files and digest_file(files[k]) == v for k, v in old.items()):
            files[manifest] = root / manifest
    return files


def _csv_edit(path, table, spec_dir):
    parts = read_table(path)['partitions']
    if set(parts) != {table['name']}:
        raise ValueError(f'{path.name} 分区不匹配，需手工确认')
    old = parts[table['name']]['source']
    new = partition_source(table)
    matches = list(FILE_CALL.finditer(old))
    if len(matches) != 1 or FILE_CALL.sub('<CSV>', old) != FILE_CALL.sub('<CSV>', new):
        raise ValueError(f'{path.name} CSV 分区与规格不一致，保留手工 M，请先核对')
    # 允许跨系统更换根目录，但不能把人工改指的另一份 CSV 当作原数据源。
    relative_csv = Path(table['csv']).relative_to(spec_dir).as_posix()
    old_source = matches[0][1].replace('\\', '/')
    if not ('/' + old_source).endswith('/' + _m_text(relative_csv)[1:-1]):
        raise ValueError(f'{path.name} 原 CSV 路径与规格中的 {relative_csv} 不一致，请先核对')
    # 只替换分区内的调用，绝不全局替换 DAX 或其他字符串中的同名路径。
    data = path.read_bytes()
    before = ('\t\t\t\t' + old.replace('\n', '\n\t\t\t\t')).encode()
    if b'\r\n' in data:
        before = before.replace(b'\n', b'\r\n')
    if data.count(before) != 1:
        raise ValueError(f'{path.name} 无法唯一定位 CSV 分区')
    after = before.replace(matches[0][0].encode(), FILE_CALL.search(new)[0].encode())
    return data.replace(before, after)


def _copy_project(entry, spec, spec_dir, dest):
    files = project_files(entry)
    manifest = files.pop(f'.{entry.stem}.pbipgen.json', None)
    model_folder = folders(entry)[1].name
    edits = {}
    for t in spec.get('tables', []):
        if t.get('csv'):
            key = f'{model_folder}/definition/tables/{t["name"]}.tmdl'
            if key not in files:
                raise ValueError(f'缺少表 {key}')
            edits[key] = _csv_edit(files[key], t, spec_dir)

    def render(target):
        for key, path in files.items():
            out = target / key
            out.parent.mkdir(parents=True, exist_ok=True)
            if key in edits:
                out.write_bytes(edits[key])
            else:
                shutil.copyfile(path, out)

    # 仅当清单覆盖全部文件时才能重新授予生成器管理权。
    if manifest and _json(manifest)['files'].keys() == files.keys():
        publish(dest, entry.stem, render)
    else:
        render(dest)


def relocate(entry, spec, dest):
    model = _load_spec(spec)[1] if spec else {}
    if spec:
        errors, warnings = validate(model)
        if errors or warnings:
            raise ValueError('\n'.join(errors + warnings))
    if entry:
        _copy_project(entry, model, spec.resolve().parent if spec else None, dest)
        local = dest / entry.name
    else:
        publish_validated(model, dest)
        local = dest / (model['name'] + '.pbip')
    warnings = []
    errors, count = check(local, spec, warnings=warnings)
    if errors or warnings:
        raise ValueError('\n'.join(errors + warnings))
    external = [t['name'] + ' 自定义 M' for t in model.get('tables', []) if t.get('m')]
    if not spec:
        external.append('缺少规格，需自行确认数据来源')
    managed = {t['name'] for t in model.get('tables', []) if t.get('csv')}
    for path in (folders(local)[1] / 'definition').rglob('*.tmdl'):
        if path.parent.name == 'tables' and path.stem in managed:
            continue
        text = path.read_text(encoding='utf-8-sig')
        for match in FILE_CALL.finditer(text):
            external.append(f'{path.name} File.Contents {match[1]}')
        if re.search(r'File\.Contents|Web\.Contents|Sql\.Database|Folder\.Files|Odbc\.', FILE_CALL.sub('', text), re.I):
            external.append(f'{path.name} 外部或动态数据源')
    return {'entry': local.name, 'visuals': count, 'external': external,
            'refresh': '需配置外部源' if external else '源文件和工程静态检查通过，待 Desktop 刷新'}
