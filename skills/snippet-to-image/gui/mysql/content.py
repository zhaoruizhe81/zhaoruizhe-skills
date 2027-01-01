"""Prepare offline display fields for Workbench and MySQL command line sessions."""
import json
import re

from scripts.apps.editor import label, names, settings, styled_lines
from scripts.content.scene import fields, strings
from scripts.content.source import prepare_text, read_source_text, source_lexer
from scripts.grid_data import parse_grid, selected_cell
from scripts.shared.themes import LIGHT_SQL
from scripts.sql_tables import mysql_table


PANELS = {
    'connection': ('parameters', 'ssl', 'advanced', 'error'),
    'client': ('ready', 'error', 'disconnected', 'continuation'),
    'terminal': ('ready', 'continuation', 'error', 'disconnected', 'password'),
}


_MASK = '********'
_PASSWORD_COLUMNS = {'password', 'passwd', 'pwd', 'authentication_string', '密码'}
_PASSWORD = re.compile(r'(?im)^([ \t]*(?:Enter password|Password|请输入密码)[:：][ \t]*)([^\r\n]*)')
_SECRET = re.compile(r'''(?ix)(\bidentified\s+(?:with\s+\w+\s+)?by\s+|\b(?:password[123]?|passwd|pwd|mysql_pwd)\s*=\s*|
                         (?<!\S)(?-i:-p)(?=\S)|--password[123]?[ \t]+)
                         (?:'(?:''|\\.|[^'\\])*'|"(?:""|\\.|[^"\\])*"|[^\s;]+)''')
_CONTINUATION = re.compile(r'''^\s*(?:-|['"`]|/\*)>''')
_ERROR = re.compile(r'^(?:ERROR\b|Error Code:|Access denied)', re.I)


def _mask(text):
    text = _PASSWORD.sub(lambda m: m[1] + (_MASK if m[2] else ''), text)
    text = _SECRET.sub(lambda m: m[1] + _MASK, text)
    if '@' in text:
        text = re.sub(r'(\b[^/\s:@]{1,128}:)[^\s/]+@', r'\1********@', text)
    return text


def _mask_transcript(text):
    # A transcript can include an already formatted ASCII result instead of a CSV export.
    if '|' not in text:
        return text
    lines = text.split('\n')
    columns = set()
    for index, line in enumerate(lines):
        if line.startswith('|'):
            cells = line.split('|')
            if columns:
                for col in columns:
                    if col < len(cells) - 1 and cells[col].strip() not in ('', 'NULL'):
                        cells[col] = _MASK.center(len(cells[col]))
                lines[index] = '|'.join(cells)
            else:
                columns = {i for i, name in enumerate(cells) if name.strip().lower() in _PASSWORD_COLUMNS}
        elif not line.startswith('+-'):
            columns.clear()
    return '\n'.join(lines)


def _grid(text, suffix):
    headers, rows, numeric = parse_grid(text, suffix)
    if len(headers) > 512 or len(rows) > 5000 or len(headers) * len(rows) > 100000:
        raise ValueError('MySQL GUI exceeds 512 columns, 5000 rows or 100000 cells')
    for col, header in enumerate(headers):
        sensitive = header.strip().lower() in _PASSWORD_COLUMNS
        for row in rows:
            if row[col] is not None:
                row[col] = _MASK if sensitive else _mask(row[col])
        if sensitive:
            numeric[col] = False
    return headers, rows, numeric


def _scene(plan):
    req, view = plan.request, plan.spec.view
    raw = '' if req.mysql_table else plan.raw
    data = {}
    if not req.plain_text and raw.lstrip().startswith('{'):
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError('MySQL scene must be an object')
        data.pop('password', None)
        raw = ''
    common = dict(connection='' if view == 'terminal' else 'Local instance MySQL80', database='', state='')
    if view == 'connection':
        scene = fields(data, 'connection', **common, host='127.0.0.1', port=3306, user='root',
                       ssl='If available', message=raw)
        if not 1 <= scene['port'] <= 65535:
            raise ValueError('MySQL port must be between 1 and 65535')
        for key in ('host', 'user', 'ssl'):
            scene[key] = label(scene[key], key)
    elif view == 'client':
        scene = fields(data, 'client', **common, tables=[], sql=raw, message='', time='', duration='')
        if req.tables is not None:
            scene['tables'] = names(req.tables, 'tables')
        strings(scene['tables'], 'tables')
        scene['tables'] = [_mask(name) for name in scene['tables']]
        if scene['tables'] and not (req.database or scene['database']):
            scene['database'] = 'mydb'
    else:
        scene = fields(data, 'terminal', **common, transcript=raw)
    for key in ('connection', 'database'):
        if getattr(req, key) is not None:
            scene[key] = label(getattr(req, key), key)
    state = scene.pop('state')
    panel = req.panel or state or None
    if panel and panel not in PANELS[view]:
        raise ValueError(f'MySQL {view} state must be one of {", ".join(PANELS[view])}')
    for key in ('sql', 'transcript'):
        if key in scene:
            scene[key] = _mask_transcript(prepare_text(scene[key], decode=req.decode_escapes))
    return {key: _mask(value) if isinstance(value, str) else value for key, value in scene.items()}, panel


def _state(line):
    if re.match(r'(?i)^(?:bye\b|not connected|disconnected|error (?:2002|2003|2006|2013)\b)', line):
        return 'disconnected'
    if _ERROR.match(line):
        return 'error'
    if _CONTINUATION.match(line):
        return 'continuation'
    if _PASSWORD.match(line):
        return 'password'
    return 'ready'


def _session(text, panel, table):
    text = text.replace('\r', '\n').removesuffix('\n')
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', text):
        raise ValueError('MySQL GUI expects a plain session. Use --app mysql --frame none --ansi for ANSI logs')
    last = text.rstrip().rsplit('\n', 1)[-1]
    state = panel or _state(last)
    if state == 'password':
        if not _PASSWORD.match(last):
            text = 'Enter password: ' + (_MASK if text else '')
    elif state == 'continuation':
        if not _CONTINUATION.match(last):
            text = (text + '\n' if text else '') + '    -> '
    elif state == 'ready' and (not text or table or (panel and not last.startswith('mysql>'))):
        text = (text + '\n\n' if text else '') + 'mysql> '
    elif not text:
        text = 'Not connected.' if state == 'disconnected' else 'ERROR'
    if text.endswith('mysql>') or _CONTINUATION.fullmatch(text.rsplit('\n', 1)[-1]):
        text += ' '
    return text, state


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    data, panel = _scene(plan)
    config = settings(plan, req.input.name if req.input and req.input.suffix.lower() == '.sql' else 'Query 1')
    config.update(view=view, locale=req.locale or 'en-US', version='8.0', tabs=[_mask(tab) for tab in config['tabs']])
    if view == 'connection':
        return dict(config, **data, panel=panel or ('error' if _ERROR.match(data['message']) else 'parameters'))

    text = data.pop('transcript' if view == 'terminal' else 'sql')
    if req.mysql_table:
        grid = _grid(plan.raw, req.input.suffix if req.input else '')
        text = mysql_table(*grid, tab_size=req.tab_size)[0]
    if view == 'terminal':
        text, state = _session(text, panel, req.mysql_table)
        return dict(config, **data, panel=state, rows=req.rows, panes=[dict(text=text, boxes=[])], focus=0)

    result = None
    if plan.results:
        path, = plan.results
        headers, rows, numeric = _grid(read_source_text(path), path.suffix)
        result = dict(headers=headers, rows=rows, numeric=numeric, selected=selected_cell(req.select_cell, headers, rows))
    transcript = req.mysql_table or (not result and re.search(r'(?im)^(mysql>|ERROR\b|    ->|Bye$)', text))
    sql = '' if transcript else text
    state = panel or _state((data['message'] or (text if transcript else '')).rstrip().rsplit('\n', 1)[-1])
    lexer = None if req.plain_text else source_lexer('mysql', req.input, sql)
    return dict(config, **data, panel=state, result=result, transcript=text if transcript else '',
                code=styled_lines(sql, LIGHT_SQL, lexer=lexer), action=sql.strip())
