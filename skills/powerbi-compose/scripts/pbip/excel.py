"""显式映射工作表。导出 CSV 和直接复算共用行读取，保留工作表物理位置。"""
import csv
import json
import shutil
from datetime import datetime
from pathlib import Path

from .fingerprints import snapshot
from .model import _column_type
from .readback import _json
from .source_data import name, obj, typed


def workbook_path(path, mapping):
    path = path.parent / name(mapping.get('workbook'), 'workbook')
    if path.suffix.lower() not in ('.xlsx', '.xlsm'):
        raise ValueError('工作簿应为 xlsx 或 xlsm')
    return path.resolve()


def _sheet(book, table):
    obj(table, '工作表映射', {'name', 'sheet', 'header', 'columns'})
    label = name(table.get('sheet'), 'sheet')
    header = table.get('header', 1)
    cols = table.get('columns')
    if (label not in book.sheetnames or type(header) is not int or header < 1
            or not isinstance(cols, list) or not cols):
        raise ValueError(f'{label} 请核对工作表名、表头行号和 columns')
    sheet = book[label]
    sheet.reset_dimensions()
    records = sheet.iter_rows(min_row=header)
    titles = [str(c.value).strip() if c.value is not None else '' for c in next(records, ())]
    index, fields, kinds = {}, [], {}
    for col in cols:
        obj(col, '字段映射', {'source', 'name', 'type'})
        src = name(col.get('source'), 'source')
        field = name(col.get('name'), 'name')
        if titles.count(src) != 1 or field.casefold() in {k.casefold() for k in index}:
            raise ValueError(f'{label} 第 {header} 行 {src} 缺失、重名或映射列 {field} 重复')
        index[field] = titles.index(src)
        kind = _column_type(col)
        kinds[field] = 'date' if col.get('type', '').lower() == 'date' else kind
        fields.append(dict(name=field, type=col.get('type', 'text')))
    rows, locations = [], []
    for number, cells in enumerate(records, header+1):
        row = {}
        for field, i in index.items():
            cell = cells[i] if i < len(cells) else None
            value = cell.value if cell else None
            if cell and cell.data_type in ('e', 'f'):
                raise ValueError(f'{label}!{cell.coordinate} 含公式或错误值，请先核实并转换为值')
            if isinstance(value, datetime):
                if kinds[field] == 'date' and value == value.replace(hour=0, minute=0, second=0, microsecond=0):
                    value = value.date()
                value = value.isoformat()
            try:
                typed(value, kinds[field])
            except ValueError as exc:
                raise ValueError(f'{label} 第 {number} 行 {field} {exc}') from exc
            row[field] = value
        if any(v is not None for v in row.values()):
            rows.append(row)
            locations.append(number)
    if not rows:
        raise ValueError(f'{label} 未找到映射数据行')
    return dict(name=table['name'], columns=fields, rows=rows), dict(sheet=label, header=header,
                columns=cols, sourceRows=locations)


def read_excel(path, mapping):
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ValueError('Excel 导入和复算需安装 openpyxl==3.1.5') from exc
    obj(mapping, 'Excel 映射', {'workbook', 'tables', 'relationships'})
    if not isinstance(mapping.get('tables'), list) or not mapping['tables']:
        raise ValueError('Excel 映射需要非空 tables')
    tables, traces, seen = [], {}, set()
    book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        for table in mapping['tables']:
            tn = name(obj(table, '表').get('name'), '表名')
            if tn.casefold() in seen:
                raise ValueError(f'重复表名 {tn}')
            seen.add(tn.casefold())
            data, traces[tn] = _sheet(book, table)
            tables.append(data)
    finally:
        book.close()
    return dict(tables=tables, relationships=mapping.get('relationships', [])), traces


def import_excel(mapping, out):
    files = snapshot({'mapping': mapping})
    config = _json(mapping)
    paths = {'mapping': mapping, 'workbook': workbook_path(mapping, config)}
    files.update(snapshot({'workbook': paths['workbook']}))
    data, traces = read_excel(paths['workbook'], config)
    if files != snapshot(paths):
        raise ValueError('导入期间工作簿或映射已更改')
    out.mkdir(parents=True, exist_ok=False)
    try:
        for i, table in enumerate(data['tables'], 1):
            table['csv'] = f'{i:03d}.csv'
            with (out / table['csv']).open('x', encoding='utf-8-sig', newline='') as stream:
                writer = csv.DictWriter(stream, [c['name'] for c in table['columns']])
                writer.writeheader()
                writer.writerows(table.pop('rows'))
        for filename, content in [('tables.json', data), ('mapping.json', dict(files=files, tables=traces))]:
            (out / filename).write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception:
        shutil.rmtree(out)
        raise
    return dict(files=files, rows={k: len(t['sourceRows']) for k, t in traces.items()})
