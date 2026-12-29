"""已有工程的独立工作副本，以及只读模型证据。"""
import json
import re
import shutil
from pathlib import Path

from .readback import unique_keys
from .tmdl_reader import _blocks, _ENDPOINT, _name


def _read(path):
    return json.loads(path.read_text('utf-8-sig'), object_pairs_hook=unique_keys)


def _child(root, name, suffix):
    if not isinstance(name, str) or not name.endswith(suffix) or re.search(r'[:/\\]', name):
        raise ValueError(f'仅支持同目录 {suffix} 工程引用')
    path = root / name
    if not path.is_dir() or path.resolve() != path:
        raise ValueError(f'缺少目录或引用重定向 {path}')
    return path


def folders(entry):
    try:
        artifact, = _read(entry)['artifacts']
        report = _child(entry.parent, artifact['report']['path'], '.Report')
        ref = report / 'definition.pbir'
        if ref.resolve() != ref:
            raise ValueError('报表入口重定向')
        name = _read(ref)['datasetReference']['byPath']['path'].replace('\\', '/')
        if not name.startswith('../'):
            raise ValueError('模型应与报表目录同级')
        return report, _child(entry.parent, name[3:], '.SemanticModel')
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError('需要单报表、本地模型 PBIP') from exc


def project_files(entry, out):
    paths = {}
    for root in folders(entry):
        if out.resolve().is_relative_to(root):
            raise ValueError('输出不能位于源工程内')
        for path in root.rglob('*'):
            if path.is_symlink() or path.resolve() != path:
                raise ValueError(f'工程文件重定向 {path}')
            if path.is_file() and '.pbi' not in path.parts and path.suffix.lower() not in ('.abf','.pbix'):
                paths['project:' + path.relative_to(entry.parent).as_posix()] = path
    return paths


def copy_project(entry, out, paths, workbook):
    for src in [entry, *(p for key,p in paths.items() if key.startswith('project:'))]:
        dst = out / src.relative_to(entry.parent)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src.open('rb') as reader, dst.open('xb') as writer:
            shutil.copyfileobj(reader, writer)
    if workbook:
        expr = folders(out / entry.name)[1] / 'definition/expressions.tmdl'
        text = expr.read_bytes().decode('utf-8')
        value = str(workbook.resolve()).replace('#(', '#(#)(').replace('"','""')
        if '\n' in value or '\r' in value:
            raise ValueError('FilePath 不能包含换行')
        text, n = re.subn(r'(?m)^(\ufeff?expression FilePath *= *)"(?:[^"]|"")*"(?= +meta |\r?$)',
                          lambda m: m[1] + '"' + value + '"', text)
        if n != 1:
            raise ValueError('需要唯一的 FilePath 文本参数')
        expr.write_bytes(text.encode())


def declared(entry):
    root = folders(entry)[1] / 'definition'
    relations = []
    for path in (root/'model.tmdl', root/'relationships.tmdl'):
        if not path.exists():
            continue
        for head, lines in _blocks(path.read_text('utf-8-sig').splitlines()):
            if not head.startswith('relationship '):
                continue
            props = {k.strip(): v.strip() for k, _, v in (line.partition(':') for line in lines)}
            rel = {'active': props.get('isActive','true').lower() == 'true'}
            for side in ('from','to'):
                m = _ENDPOINT.fullmatch(props.get(side+'Column',''))
                if not m:
                    raise ValueError(f'{head} 的 {side} 端点待人工确认')
                rel[side] = f'{_name(m[1])}[{_name(m[2])}]'
            relations.append(rel)
    return {'relationships': relations}


def diagnostics(entry):
    from .preflight import dax_issues, m_issues
    for file in (folders(entry)[1]/'definition/tables').glob('*.tmdl'):
        text = file.read_text('utf-8-sig')
        for issue in (*m_issues(text), *dax_issues(text)):
            yield f'{file.name} {issue}'


def model_errors(model, contract):
    if not isinstance(model, dict) or not model.get('tables') or not isinstance(model.get('relationships'),list):
        return ['缺少 TOM 模型证据']
    errors = []
    for table in model['tables']:
        name = table['name']
        if not table['partitions']:
            errors.append(f'分区缺失 {name}')
        for obj in table['errors']:
            errors.append(f"DAX 编译错误 {name}[{obj['name']}] {obj['error']}")
        for part in table['partitions']:
            if part.get('error') or part['state'] != 'Ready':
                errors.append(f"分区异常 {name} {part['state']} {part.get('error') or ''}")
    for key in ('tables','relationships'):
        if key+'Count' in contract and len(model[key]) != contract[key+'Count']:
            errors.append(f"{key} 数量期望 {contract[key+'Count']}，实际 {len(model[key])}")
    for rel in contract.get('relationships', []):
        if not any(row.get('active') is rel['active'] and row.get('from') == rel['from'] and row.get('to') == rel['to']
                   for row in model['relationships']):
            errors.append(f"关系缺失或活动性错误 {rel['from']} → {rel['to']} active={rel['active']}")
    return errors


def category(error):
    for label, pattern in [('M 解析','类型声明多余 type'), ('超时','超时|timeout'), ('首次加载','首次加载失败'),
                           ('DAX 编译','DAX 编译错误'), ('关系','关系缺失|relationships 数量'),
                           ('M 解析','Expression.SyntaxError|Token |令牌|标记|应为|无效的标识符'),
                           ('DAX 编译','DAX|度量值|计算列'), ('数据源','FilePath|DataSource|FileNotFound|找不到|访问被拒绝|文件不存在|数据组合')]:
        if re.search(pattern, error, re.I):
            return label
    return '加载或刷新'
