"""Parse delimited text or JSON into display strings and column alignment hints."""
import csv
import io
import json
import re


_NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')


class _JsonNumber(str):
    """Keep number spelling intact while distinguishing numbers from column names."""


def _invalid_number(token):
    raise ValueError(f'Invalid JSON number: {token}')


def _json_cell(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, str):
        return str(value)
    raise ValueError('Nested JSON values are not supported in grid cells')


def _json_grid(text):
    data = json.loads(text, parse_int=_JsonNumber, parse_float=_JsonNumber,
                      parse_constant=_invalid_number)
    if isinstance(data, list):
        if not all(isinstance(record, dict) for record in data):
            raise ValueError('Expected an array of JSON objects')
        headers = list(dict.fromkeys(key for record in data for key in record))
        rows = [[_json_cell(record.get(key)) for key in headers] for record in data]
        return headers, rows

    if not isinstance(data, dict):
        raise ValueError('Expected JSON objects or a grid with columns and rows')
    headers = data.get('columns')
    rows = data.get('rows')
    if not isinstance(headers, list) or not all(type(name) is str for name in headers):
        raise ValueError('JSON columns must be an array of strings')
    if not isinstance(rows, list) or not all(isinstance(row, list) for row in rows):
        raise ValueError('JSON rows must be an array of arrays')
    return headers, [[_json_cell(value) for value in row] for row in rows]


def _detect_format(text):
    if text.lstrip().startswith(('[', '{')):
        return '.json'
    # Only unquoted tabs in the first logical record indicate TSV.
    quoted = False
    for match in re.finditer(r'["\t\r\n]', text):
        if match[0] == '"':
            quoted = not quoted
        elif not quoted:
            return '.tsv' if match[0] == '\t' else '.csv'
    return '.csv'


def _delimited_grid(text, delimiter, sql_nulls):
    reader = csv.reader(io.StringIO(text, newline=''), delimiter=delimiter, strict=True)
    try:
        headers = next(reader, [])
        if not sql_nulls:
            return headers, list(reader)
        rows = [[None if value in ('NULL', r'\N') else value for value in row]
                for row in reader]
    except csv.Error as exc:
        raise ValueError(f'Invalid grid at line {reader.line_num}: {exc}') from exc
    return headers, rows


def selected_cell(value, headers, rows):
    if value is None:
        return None
    row, column = map(int, value.split(','))
    if not 1 <= row <= len(rows) or not 1 <= column <= len(headers):
        raise ValueError('--select-cell outside the result grid')
    return row, column


def parse_grid(
    text: str, suffix: str = '', *, sql_nulls: bool = True,
) -> tuple[list[str], list[list[str | None]], list[bool]]:
    """Return headers, rectangular rows and numeric flags, preserving cell spelling."""
    text = text.removeprefix('\ufeff')
    suffix = suffix.lower()
    if suffix not in ('.csv', '.tsv', '.json'):
        suffix = _detect_format(text)
    if suffix == '.json':
        headers, rows = _json_grid(text)
    else:
        headers, rows = _delimited_grid(text, '\t' if suffix == '.tsv' else ',', sql_nulls)

    if not any(name.strip() for name in headers):
        raise ValueError('Grid requires a header')
    numeric = [False] * len(headers)
    for index, row in enumerate(rows, 1):
        if len(row) != len(headers):
            raise ValueError(f'Data row {index} has {len(row)} fields, expected {len(headers)}')
    for column in range(len(headers)):
        for row in rows:
            value = row[column]
            if value is None or value == '':
                continue
            numeric[column] = bool(_NUMBER.fullmatch(value.strip()))
            if not numeric[column]:
                break
    return headers, rows, numeric
