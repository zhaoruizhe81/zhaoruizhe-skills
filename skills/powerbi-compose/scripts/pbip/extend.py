"""只在新副本追加模型与页面。未识别的原始声明按字节保留。"""
import re
import shutil
import tempfile
from pathlib import Path

from .fields import unknown_fields
from .advanced import check_rank_refs
from .fingerprints import digest_file
from .native import folders, relationship_defs
from .relationships import _check_keys
from .model import FieldIndex, build_index, tmdl_table, qid
from .project import _endpoint, render_pages, w
from .readback import report_entry, model_entry, _json
from .spec import page_name
from .tmdl_reader import _ID, _name
from .validation import _pages, _table, _objects, _name as valid_name


def _inputs(base):
    entry, _, report = report_entry(base)
    _, _, model = model_entry(base, report)
    files = [entry]
    for folder in (report, model):
        for p in folder.rglob('*'):
            if p.is_symlink() or p.resolve() != p:
                raise ValueError(f'工程包含重定向 {p}')
            if p.is_file() and '.pbi' not in p.parts and p.suffix not in ('.abf', '.pbix'):
                files.append(p)
    return {p.relative_to(base.parent).as_posix(): digest_file(p) for p in sorted(files)}


def _inventory(folder):
    idx = FieldIndex()
    tables, keyed = {}, set()
    for path in folder.glob('*.tmdl'):
        text = path.read_text('utf-8-sig')
        header = re.search(rf'^table ({_ID})\s*$', text, re.M)
        if not header:
            raise ValueError(f'无法定位表 {path}')
        table = _name(header[1])
        if table in tables:
            raise ValueError(f'重复表 {table}')
        tables[table] = path
        for block in re.split(r'(?m)(?=^\t\S)', text):
            m = re.match(rf'\t(column|measure|hierarchy) ({_ID})(?=\s|$)', block)
            if not m:
                continue
            ref = (table, _name(m[2]))
            typ = re.search(r'\bdataType: (\w+)', block)
            idx[ref] = (m[1], typ[1] if typ else None)
            if re.search(r'(?m)^\t\tisKey(?:[: ]+true)?\s*$', block):
                keyed.add(ref)
            mode = re.search(r'summarizeBy: (\w+)', block)
            if mode:
                idx.summarize[ref] = mode[1]
    return idx, tables, keyed


def _append(p, text):
    with p.open('ab') as f:
        f.write(('\n' + text.strip('\n') + '\n').encode())


def _check_graph(relations):
    endpoints, graph = {}, {}
    for edge in relations:
        pair = frozenset(tuple(x.casefold() for x in edge[s]) for s in ('from', 'to'))
        if pair in endpoints:
            raise ValueError(f"关系端点重复 {endpoints[pair]} 与 {edge['name']}")
        endpoints[pair] = edge['name']
        if edge.get('inactive'):
            continue
        start, end = (edge[s][0].casefold() for s in ('to', 'from'))
        graph.setdefault(start, []).append((end,edge['name']))
        if edge.get('both'):
            graph.setdefault(end, []).append((start,edge['name']))
    for start in graph:
        # 双向关系沿同一条边折返不构成第二条路径。
        stack, seen = [(start, ())], {start:()}
        while stack:
            current, via = stack.pop()
            for dest, name in graph.get(current, []):
                if via and via[-1] == name:
                    continue
                if dest in seen:
                    raise ValueError(f'关系 {start} → {dest} 有环或第二条筛选路径 {seen[dest]} / {via+(name,)}')
                seen[dest] = via+(name,)
                stack.append((dest,seen[dest]))


def _merge(base, delta):
    report, model_dir = folders(base.parent/(base.name+'.pbip'))
    root = model_dir / 'definition'
    folder = root / 'tables'
    idx, tables, keyed = _inventory(folder)
    relations = list(relationship_defs(root))
    sources = {name:{} for name in tables}
    model = root / 'model.tmdl'
    rel_file = root / 'relationships.tmdl'
    paths = [model] + ([rel_file] if rel_file.exists() else [])
    old = '\n'.join(p.read_text('utf-8-sig') for p in paths)
    rels = set()
    for edge in relations:
        label = edge['name'].strip("'").replace("''", "'").casefold()
        if label in rels:
            raise ValueError(f'关系重名 {label}')
        rels.add(label)
        fields = [idx.get(edge[side]) for side in ('from','to')]
        if any(not field or field[0] != 'column' for field in fields):
            raise ValueError(f'已有关系 {label} 关系缺列')
        if fields[0][1] and fields[1][1] and fields[0][1] != fields[1][1]:
            raise ValueError(f'已有关系 {label} 关系类型不匹配')
    additions = {k: [] for k in ('tables','calc','measures','relationships','pages')}
    warnings, errors = [], []
    required = delta.pop('requireRelationships', [])
    if not any(delta.get(k) for k in additions):
        raise ValueError('增量没有待新增的对象')
    if not isinstance(required, list) or any(not isinstance(x,str) for x in required):
        raise ValueError('requireRelationships 必须为关系名数组')
    errors.extend(unknown_fields(delta))
    if delta.keys() - {'tables','relationships','pages'}:
        raise ValueError('增量仅允许 tables、relationships、pages 和 requireRelationships')
    declared = set()
    for t in _objects(delta, 'tables'):
        tn = valid_name(t.get('name'), '表', path=True)
        if tn.casefold() in declared:
            raise ValueError(f'重复表声明 {tn}')
        declared.add(tn.casefold())
        _table(t, errors, warnings, [])
        existed = tn in tables
        if existed and t.keys() - {'name','calc','measures'}:
            raise ValueError(f'已有表 {tn} 仅可追加 calc、measures')
        if not existed and (tn.casefold() in {n.casefold() for n in tables} or (folder/f'{tn}.tmdl').exists()):
            raise ValueError(f'表名冲突 {tn}')
        extra = build_index({'tables':[t]})
        for key, (kind, _) in extra.items():
            if any(n.casefold()==key[1].casefold() and (a==tn or k==kind=='measure') for (a,n),(k,_) in idx.items()):
                raise ValueError(f'同名冲突 {tn}[{key[1]}]')
        idx.update(extra)
        idx.summarize.update(extra.summarize)
        for group in ('calc','measures'):
            additions[group].extend(f"{tn}[{item['name']}]" for item in t.get(group, []))
        text = tmdl_table(t)
        if existed:
            body = text.split('\n\n', 1)[1].split('\n\tpartition ', 1)[0]
            if not body.startswith(('\tmeasure ', '\tcolumn ')):
                raise ValueError(f'{tn} 没有可追加成员')
            _append(tables[tn], body)
        else:
            if not ('m' in t or 'rows' in t):
                raise ValueError(f'新增表 {tn} 请使用内联 rows 或 m')
            sources[tn] = t
            keyed.update((tn,c['name']) for c in t.get('columns',[]) if c.get('isKey'))
            tables[tn] = folder / (tn + '.tmdl')
            w(tables[tn], text)
            if re.search(r'(?m)^ref table ',old):
                _append(model,'ref table '+qid(tn))
            additions['tables'].append(tn)
    for rel in _objects(delta,'relationships'):
        name = valid_name(rel.get('name'),'关系')
        if name.casefold() in rels:
            raise ValueError(f'关系重名 {name}')
        ends = []
        for side in ('from','to'):
            obj = rel.get(side)
            if not isinstance(obj,dict) or not all(isinstance(obj.get(n),str) for n in ('table','column')):
                raise ValueError(f'{name} 缺少关系端点 {side}')
            key = obj['table'], obj['column']
            if idx.get(key, (None,))[0] != 'column':
                raise ValueError(f'{name} 关系缺列 {key}')
            ends.append(key)
        if idx[ends[0]][1] != idx[ends[1]][1] or ends[1] not in keyed:
            raise ValueError(f'{name} 关系类型不匹配或一端没有声明唯一键 {ends[1]}')
        if type(rel.get('inactive', False)) is not bool:
            raise ValueError(f'{name}.inactive 必须是布尔值')
        missing = _check_keys(sources, *(key+(idx[key][1],) for key in ends))
        if missing:
            raise ValueError(f'关系 {name} 有 {missing} 行未匹配')
        relations.append(dict(name=name, inactive=rel.get('inactive',False), **{'from':ends[0], 'to':ends[1]}))
        _append(rel_file if rel_file.exists() or 'ref table ' in old else model,
                f"relationship {qid(name)}\n\tfromColumn: {_endpoint(rel['from'])}\n\ttoColumn: {_endpoint(rel['to'])}"
                + ('\n\tisActive: false' if rel.get('inactive') else ''))
        rels.add(name.casefold())
        additions['relationships'].append(name)
    _check_graph(relations)
    for name in required:
        if name.casefold() not in rels:
            errors.append(f'缺少必需关系 {name}')
    check_rank_refs(delta.get('tables', []), idx)
    pages = _objects(delta,'pages')
    _pages(pages,idx,errors,warnings)
    if errors:
        raise ValueError('\n'.join(errors))
    meta = report/'definition/pages/pages.json'
    info = _json(meta)
    for i,p in enumerate(pages):
        name = page_name(i,p)
        if name.casefold() in {x.casefold() for x in info['pageOrder']} or (meta.parent / name).exists():
            raise ValueError(f'页面同名冲突 {name}')
        info['pageOrder'].append(name)
        additions['pages'].append(name)
    if pages:
        w(meta,info)
        render_pages(report,pages,additions['pages'],idx)
    return additions, warnings


def extend(project, delta, out=None):
    project, delta = Path(project), Path(delta).resolve()
    project = project.parent.resolve() / project.name
    if project.resolve() != project:
        raise ValueError('工程入口不能重定向')
    if project.suffix.lower() != '.pbip':
        raise ValueError('预览或扩展前请用 Desktop 另存为 PBIP')
    base = project.with_suffix('')
    files = _inputs(base)
    receipt = base.parent / f'.{base.name}.extensions.json'
    prior = _json(receipt) if receipt.exists() else {}
    key = digest_file(delta)
    if prior and prior.get('files') != files:
        raise ValueError('扩展后工程有变化，请先核对手工修改')
    spec = _json(delta)
    if out is not None:
        out = Path(out).resolve()
        if out.exists() or any(out.is_relative_to(folder) for folder in folders(project)):
            raise ValueError('必须指定工程外不存在的新目录')
        out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent if out else None) as tmp:
        dest = Path(tmp).resolve()/'new'
        for rel in files:
            (dest/rel).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(base.parent/rel,dest/rel)
        if _inputs(dest/base.name)!=files:
            raise ValueError('复制过程中输入发生变化')
        applied = prior.get('applied',[])
        changes, warnings = ({}, []) if key in applied else _merge(dest/base.name,spec)
        after = _inputs(dest/base.name)
        result = dict(preview=out is None, delta=key, additions=changes, warnings=warnings,
                      changed=[k for k in after if files.get(k)!=after[k]],
                      pending=['新增表达式和已有表唯一性需刷新后验证'])
        w(dest/receipt.name, dict(applied=applied+([key] if key not in applied else []),files=after))
        if _inputs(base)!=files or digest_file(delta)!=key:
            raise ValueError('输入发生变化')
        if out is not None:
            dest.rename(out)
        return result
