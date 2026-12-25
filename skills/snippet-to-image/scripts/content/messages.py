"""Extract messages and their status without choosing a visual style."""
import json
import math
import re


def _message(record):
    keys = {'status', 'message', 'error', 'affected_rows', 'elapsed', 'elapsed_ms'}
    if not isinstance(record, dict) or not record or record.keys() - keys:
        raise ValueError('expected a message object with fields: ' + ', '.join(sorted(keys)))
    status = record.get('status')
    if 'status' in record and status not in ('success', 'error'):
        raise ValueError('message status must be success or error')
    if 'error' in record:
        if status == 'success':
            raise ValueError('a successful message cannot contain an error')
        status = 'error'
    if status:
        yield '执行成功' if status == 'success' else '执行失败', status
    for key in ('message', 'error'):
        if key in record:
            value = record[key]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f'{key} must be nonempty text')
            for line in value.splitlines():
                yield line, 'error' if status == 'error' else None
    if 'affected_rows' in record:
        count = record['affected_rows']
        if type(count) is not int or count < 0:
            raise ValueError('affected_rows must be a nonnegative integer')
        yield f'影响的行数: {count}', None
    if 'elapsed_ms' in record:
        value = record['elapsed_ms']
        if ('elapsed' in record or type(value) not in (int, float) or value < 0
                or isinstance(value, float) and not math.isfinite(value)):
            raise ValueError('use either nonnegative elapsed_ms or elapsed with units')
        yield f'时间: {value} ms', None
    elif 'elapsed' in record:
        value = record['elapsed']
        if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1:
            raise ValueError('elapsed must be a single line of text including units')
        yield f'时间: {value}', None


def messages(text, suffix):
    if not text.strip():
        raise ValueError('expected message text or JSON')
    if suffix.lower() == '.json' or re.match(r'\s*(?:\{|\[\s*[\{\]])', text):
        data = json.loads(text)
        records = data if isinstance(data, list) else [data]
        if not records:
            raise ValueError('empty message list')
        for record in records:
            yield from _message(record)
        return
    for line in text.splitlines():
        status = None
        if re.search(r'(?i)^\s*>?\s*(?:\[?(?:err(?:or)?|failed)\b|错误|执行失败|\d{4}\s+-\s+)', line):
            status = 'error'
        elif re.search(r'(?i)^\s*>?\s*(?:\[?(?:ok|success)\b|执行成功|query ok\b)', line):
            status = 'success'
        yield line, status
