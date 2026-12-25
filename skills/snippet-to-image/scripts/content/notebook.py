"""Read notebook documents as data. No kernel, imports from the notebook or file references."""
import json
import re


def multiline(value, field):
    if isinstance(value, str):
        return value
    if isinstance(value, list) and all(isinstance(part, str) for part in value):
        return ''.join(value)
    raise ValueError(f'{field} must be text or an array of strings')


def count(value):
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError('execution_count must be a nonnegative integer or null')
    return value


def load_notebook(text):
    try:
        doc = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError(f'invalid .ipynb JSON: {exc}') from None
    if not isinstance(doc, dict) or doc.get('nbformat') != 4 or not isinstance(doc.get('cells'), list):
        raise ValueError('expected a Jupyter nbformat 4 document with a cells array')
    metadata = doc.get('metadata', {})
    if not isinstance(metadata, dict):
        raise ValueError('expected an object for .ipynb metadata')
    kernel, info = metadata.get('kernelspec', {}), metadata.get('language_info', {})
    if not isinstance(kernel, dict) or not isinstance(info, dict):
        raise ValueError('invalid .ipynb kernelspec or language_info')
    language = info.get('name') or kernel.get('language') or 'python'
    display = kernel.get('display_name') or kernel.get('name') or language
    if not isinstance(language, str) or not isinstance(display, str):
        raise ValueError('invalid .ipynb kernel or language name')
    return doc['cells'], language, display


def selected_indices(size, selector, active):
    if selector is None:
        indices = range(1, size + 1)
    else:
        selected = set()
        for part in selector.split(','):
            match = re.fullmatch(r'([1-9][0-9]*)(?:-([1-9][0-9]*))?', part.strip())
            if not match:
                raise ValueError('--cells expects numbers or ranges such as 1,3-5')
            first, last = int(match[1]), int(match[2] or match[1])
            if not first <= last <= size:
                raise ValueError(f'--cells range {part} outside notebook (1..{size}) or reversed')
            selected.update(range(first, last + 1))
        indices = sorted(selected)
    if active is not None and active not in indices:
        raise ValueError('--active-cell must be one of the selected notebook cells')
    return indices


def outputs(items):
    """Coalesce stream chunks before ANSI decoding, including partial lines and returns."""
    if not isinstance(items, list):
        raise ValueError('outputs must be an array')
    chunks, channel = [], None
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('invalid notebook output')
        kind = item.get('output_type')
        name = item.get('name', 'stdout') if kind == 'stream' else None
        if chunks and name != channel:
            yield ('stderr' if channel == 'stderr' else 'text'), ''.join(chunks)
            chunks.clear()
        if kind == 'stream':
            if name not in ('stdout', 'stderr'):
                raise ValueError('stream name must be stdout or stderr')
            channel = name
            chunks.append(multiline(item.get('text'), 'stream text'))
        elif kind == 'error':
            trace = item.get('traceback', [])
            if not isinstance(trace, list) or not all(isinstance(row, str) for row in trace):
                raise ValueError('traceback must be an array of strings')
            yield 'error', '\n'.join(trace) or f"{item.get('ename', 'Error')}: {item.get('evalue', '')}"
        elif kind in ('display_data', 'execute_result'):
            yield 'display', item
        else:
            raise ValueError(f'unsupported output_type: {kind}')
    if chunks:
        yield ('stderr' if channel == 'stderr' else 'text'), ''.join(chunks)
