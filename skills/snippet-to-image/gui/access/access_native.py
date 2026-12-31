"""Read local Jet/ACE tables through the optional MDB Tools command line programs."""
import csv
import io
import os
import re
import subprocess
import sys
from threading import Timer

from scripts.core.limits import MAX_INPUT_BYTES


def native(path):
    return bool(path and path.suffix.lower() in ('.accdb', '.mdb'))


def _read(tool, path, *options, name=None):
    # Quoting as argv after -- keeps filenames and object names out of option parsing.
    args = [tool, *options, '--', str(path)]
    if name is not None:
        args.append(name)
    env = dict(os.environ, MDBICONV='UTF-8')
    if sys.platform == 'darwin':
        env['LC_ALL'] = 'en_US.UTF-8'  # GLib otherwise rejects Chinese table names under LC_CTYPE=C.
    try:
        process = subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        raise ValueError(f'Access: install MDB Tools ({tool}) or supply a JSON catalog or CSV export') from None
    with process:
        deadline = Timer(20, process.kill)
        deadline.start()
        try:
            data = process.stdout.read(MAX_INPUT_BYTES + 1)
            if len(data) > MAX_INPUT_BYTES:
                process.kill()
                raise ValueError('Access export too large. Supply a smaller saved extract')
            if process.wait():
                raise ValueError(f'{tool} could not read {path.name} ({name or "catalog"})')
        finally:
            deadline.cancel()
    return data.decode('utf-8-sig')


_ID = r'"((?:[^"]|"")+)"'
_TYPES = {'Text': 'Short Text', 'Memo/Hyperlink': 'Long Text', 'Memo': 'Long Text',
          'Boolean': 'Yes/No', 'DateTime': 'Date/Time', 'Money': 'Currency', 'OLE': 'OLE Object'}
_NUMBER = {'Byte', 'Integer', 'Long Integer', 'Single', 'Double', 'Decimal', 'Numeric'}


def _schema(access, postgres):
    # The Access dialect keeps Jet type names, while the PostgreSQL export also
    # distinguishes AutoNumber (SERIAL) and lists the individual primary keys.
    keys, automatic = {}, set()
    current = None
    for line in postgres.splitlines():
        if match := re.match(r'CREATE TABLE (?:IF NOT EXISTS )?' + _ID, line):
            current = match[1].replace('""', '"')
        elif match := re.match(r'\s+' + _ID + r'\s+(?:BIG)?SERIAL\b', line):
            automatic.add((current, match[1].replace('""', '"')))
        elif match := re.match(r'ALTER TABLE ' + _ID + r' ADD CONSTRAINT .* PRIMARY KEY \((.*)\)', line):
            keys[match[1].replace('""', '"')] = {v.replace('""', '"') for v in re.findall(_ID, match[2])}
    tables = {}
    for line in access.splitlines():
        if match := re.fullmatch(r'CREATE TABLE \[(.+)\]', line):
            current = match[1]
            tables[current] = dict(name=current, fields=[])
        elif match := re.match(r'\s+\[([^\]]+)\]\s+(.+?)\s*,?\s*$', line):
            name, raw = match.groups()
            raw = raw.rstrip(', ')
            typ = raw.removesuffix(' NOT NULL').strip()
            size = ''
            if length := re.fullmatch(r'(.+?)\s*\((.+)\)', typ):
                typ, size = length.groups()
            if (current, name) in automatic:
                typ, size = 'AutoNumber', typ
            elif typ in _NUMBER:
                typ, size = 'Number', typ
            key = name in keys.get(current, ())
            tables[current]['fields'].append(dict(name=name, type=_TYPES.get(typ, typ), size=size,
                                                  key=key, required=key or raw.endswith(' NOT NULL')))
    return tables


def _relations(raw, tables):
    result = []
    for row in csv.DictReader(io.StringIO(raw, newline='')):
        source, target = row.get('szReferencedObject'), row.get('szObject')
        if source not in tables or target not in tables:
            continue
        if not row.get('szReferencedColumn') or not row.get('szColumn'):
            raise ValueError('Access relationship has a missing column')
        flags = int(row.get('grbit') or '0')
        result.append({'from': source, 'field': row['szReferencedColumn'], 'to': target,
                       'foreign': row['szColumn'], 'oneToOne': bool(flags & 1), 'integrity': not flags & 2,
                       'cascadeUpdate': bool(flags & 256), 'cascadeDelete': bool(flags & 4096)})
    return result


def catalog(path):
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_INPUT_BYTES:
        raise ValueError(f'expected a local, nonempty Access file up to {MAX_INPUT_BYTES} bytes: {path}')
    tables = _schema(_read('mdb-schema', path, '--no-relations', name='access'),
                     _read('mdb-schema', path, '--indexes', '--no-relations', name='postgres'))
    if not tables:
        raise ValueError(f'no readable local Access tables in {path.name}')
    links = _relations(_read('mdb-export', path, name='MSysRelationships'), tables)
    queries = _read('mdb-queries', path, '-L', '-1').splitlines()
    return dict(database=path.name, tables=list(tables.values()), relations=links,
                queries=[dict(name=name) for name in queries if name and not name.startswith('~')])


def export(path, table):
    return _read('mdb-export', path, '-b', 'strip', '-D', '%Y/%m/%d', '-T', '%Y/%m/%d %H:%M:%S', name=table)


def query_text(path, name):
    return _read('mdb-queries', path, name=name).strip()
