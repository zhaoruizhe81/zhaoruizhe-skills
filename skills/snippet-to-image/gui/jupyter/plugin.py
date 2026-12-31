"""Adapt a saved notebook or a single source snippet to the offline Notebook 7 view."""
from scripts.content.notebook import count, load_notebook, multiline, outputs, selected_indices
from scripts.content.source import prepare_text, source_lexer
from scripts.parsers import Theme
from scripts.apps.editor import label, styled_lines
from scripts.apps.registry import WORKBENCH, Template, ViewSpec


def _rules(view, values):
    yield ('sql_file', 'ansi', 'os', 'plain_text'), 'is unsupported by Jupyter'
    path = values.get('input')
    if path and path.suffix.lower() == '.ipynb':
        yield ('decode_escapes', 'execution_count', 'cell_output'), 'requires a source snippet, not .ipynb'


def _inherit(inherited, defaults, item):
    if any(item.get(k) is not None for k in ('input', 'text')):
        inherited.pop('execution_count', None)
        inherited.pop('cell_output', None)
    if 'cells' in item and item['cells'] != defaults.get('cells'):
        inherited.pop('active_cell', None)


def register(registry):
    notebook = Template('Jupyter Notebook', 'jupyter', 'renderJupyter', configuration,
                        lambda req: (1120, 14), min_width=360, paginate=pages)
    registry.add(ViewSpec('jupyter', 'notebook', notebook, WORKBENCH,
                          ('width', 'cells', 'active_cell', 'split_cells', 'notebook_name', 'execution_count', 'cell_output'),
                          rules=_rules, modes=('lexer',)))
    registry.application('jupyter', default='notebook', inherit=_inherit,
                         suffixes=('.ipynb',), implicit=('notebook',))


_LIGHT = Theme((255, 255, 255), (33, 33, 33), (97, 97, 97))


def _display(item, tab_size):
    from scripts.content.notebook_rich import html_table_nodes, image_output, markdown_nodes

    data, metadata = item.get('data'), item.get('metadata', {})
    if not isinstance(data, dict) or not isinstance(metadata, dict):
        raise ValueError('expected objects for output data and metadata')
    for mime in ('image/png', 'image/jpeg'):
        if mime in data:
            return image_output(mime, multiline(data[mime], mime).strip(), metadata)
    if 'text/html' in data:
        table = html_table_nodes(multiline(data['text/html'], 'text/html'))
        if table:
            return dict(kind='rich', nodes=table)
    if 'text/markdown' in data:
        return dict(kind='rich', nodes=markdown_nodes(multiline(data['text/markdown'], 'text/markdown')))
    for mime in ('text/plain', 'text/latex'):
        if mime in data:
            text = multiline(data[mime], mime)
            return dict(kind='text', lines=styled_lines(text, _LIGHT, ansi=True, tab_size=tab_size))
    raise ValueError('no supported static output in MIME bundle: ' + ', '.join(data))


def _cell(item, index, lexer, tab_size):
    if not isinstance(item, dict) or item.get('cell_type') not in ('markdown', 'code', 'raw'):
        raise ValueError('expected a code, markdown or raw cell')
    source = multiline(item.get('source'), 'source').replace('\r\n', '\n')
    kind = item['cell_type']
    cell = dict(index=index, type=kind, count=None, lines=[], nodes=[], outputs=[])
    if kind == 'markdown':
        from scripts.content.notebook_rich import markdown_nodes
        cell['nodes'] = markdown_nodes(source)
    elif kind == 'raw':
        cell['lines'] = styled_lines(source, _LIGHT)
    else:
        cell['count'] = count(item.get('execution_count'))
        cell['lines'] = styled_lines(source, _LIGHT, lexer=lexer)
        for output_type, value in outputs(item.get('outputs', [])):
            number = None
            if output_type == 'display':
                content = _display(value, tab_size)
                if value['output_type'] == 'execute_result':
                    number = count(value.get('execution_count'))
            else:
                content = dict(kind=output_type, lines=styled_lines(value, _LIGHT, ansi=True, tab_size=tab_size))
            cell['outputs'].append(dict(content, count=number))
    return cell


def _document(plan):
    req = plan.request
    if req.input and req.input.suffix.lower() == '.ipynb':
        if req.execution_count is not None or req.cell_output is not None or req.decode_escapes:
            raise ValueError('--execution-count, --cell-output and --decode-escapes apply only to a source snippet')
        return load_notebook(plan.raw)
    source = prepare_text(plan.raw, decode=req.decode_escapes)
    saved = []
    if req.cell_output is not None:
        saved.append(dict(output_type='stream', name='stdout',
                          text=prepare_text(req.cell_output, ansi=True, decode=req.decode_escapes)))
    language = req.lexer or 'python'
    kernel = 'Python 3 (ipykernel)' if language.lower() in ('python', 'python3') else language
    cell = dict(cell_type='code', source=source, execution_count=req.execution_count, outputs=saved)
    return [cell], language, kernel


def configuration(plan, clock=None):
    req = plan.request
    if req.split_cells is not None and req.split_cells < 1:
        raise ValueError('--split-cells must be positive')
    items, language, kernel = _document(plan)
    if not items:
        raise ValueError('notebook has no cells to render')
    try:
        lexer = source_lexer(req.lexer or language, None, '')
    except ValueError:
        if req.lexer:
            raise
        lexer = None  # Third-party kernels do not always have a Pygments alias.
    title = label(req.notebook_name, 'notebook-name') if req.notebook_name is not None else (
        req.input.stem if req.input else 'Untitled')
    indices = selected_indices(len(items), req.cells, req.active_cell)

    def prepare(index):
        try:
            cell = _cell(items[index - 1], index, lexer, req.tab_size)
        except ImportError as exc:
            raise ValueError(f'Jupyter rendering needs requirements.txt: {exc}') from None
        except (ValueError, RecursionError) as exc:
            raise ValueError(f'notebook cell {index}: {exc}') from None
        cell['active'] = index == (req.active_cell or indices[0])
        return cell

    # Keep single-page configurations serializable and defer other cells until their page.
    cells = map(prepare, indices)
    if not req.split_cells or req.split_cells >= len(indices):
        cells = list(cells)
    return dict(width=plan.width, frame=plan.frame, font=req.font, fontSize=plan.font_size,
                lineGap=plan.line_gap, tabSize=req.tab_size, title=title, kernel=kernel, cells=cells)


def pages(plan, config):
    size = plan.request.split_cells
    if not size:
        yield None, config
        return
    number, page = 1, []
    for cell in config['cells']:
        page.append(cell)
        if len(page) == size:
            yield number, dict(config, cells=page)
            number, page = number + 1, []
    if page:
        yield number, dict(config, cells=page)
