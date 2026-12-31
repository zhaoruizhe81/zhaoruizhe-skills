"""Shape Java source and a supplied console transcript for the Windows Eclipse workbench."""
import re
from pathlib import PureWindowsPath

from pygments.token import Comment, Keyword, Name, String

from scripts.parsers import Theme
from .project import package_rows
from scripts.apps.editor import label, styled_lines
from scripts.apps.java_project import project_settings
from scripts.apps.java_workspace import panes, register_java
from scripts.apps.registry import Template


_LIGHT = Theme((255, 255, 255), (0, 0, 0), (128, 128, 128))
_MODIFIERS = {'public', 'protected', 'private', 'static', 'final', 'abstract', 'synchronized',
              'transient', 'volatile', 'native', 'strictfp', 'default'}


def register(registry):
    editor = Template('Eclipse', 'eclipse', 'renderEclipse', configuration, lambda req: (1920, 16), min_width=480)
    tree = Template('Eclipse Package Explorer', 'eclipse', 'renderEclipse', configuration, lambda req: (480, 16))
    register_java(registry, editor, tree, variables=True)


def _variables(values):
    result = {}
    for item in values:
        name, sep, value = item.partition('=')
        if not sep or not value.isprintable():
            raise ValueError('--variable expects NAME=VALUE on one line')
        name = label(name, 'variable')
        if name in result:
            raise ValueError(f'duplicate --variable {name}')
        result[name] = value
    return [dict(name=k, value=v) for k, v in result.items()]


def _parameters(words, locals_):
    types, current, level = [], [], 0
    for word in words:
        if not level and word in (',', ')'):
            if len(current) > 1:
                locals_.add(current.pop())
                types.append(''.join(current))
            if word == ')':
                break
            current = []
        elif word != 'final' and not word.startswith('@'):
            current.append(word)
            level += word in ('<', '(')
            level -= word in ('>', ')')
    return ', '.join(types)


def _declaration_tokens(tokens):
    # Remove annotations including nested arguments before looking for method parentheses.
    annotation, depth = False, 0
    for line, token, word in tokens:
        if token in Comment or token in String or not word.strip():
            continue
        if depth:
            depth += (word == '(') - (word == ')')
            continue
        if token in Name.Decorator:
            annotation = True
            continue
        if annotation:
            annotation = False
            if word == '(':
                depth = 1
                continue
        yield line, token, word


def _members(words, locals_, fields):
    parts = [w for w in words if w not in _MODIFIERS]
    declaration = parts[:parts.index('=')] if '=' in parts else parts
    if '(' in declaration:
        pos = declaration.index('(')
        if not pos:
            return
        params = _parameters(declaration[pos + 1:], locals_)
        name = f'{declaration[pos-1]}({params})'
        result = declaration[:pos-1]
        if result[:1] == ['<']:
            level = 0
            for index, word in enumerate(result):
                level += (word == '<') - (word == '>')
                if not level:
                    result = result[index + 1:]
                    break
        if result:
            name += ' : ' + ''.join(result)
        yield 'method', name
        return
    # Commas in a type or an initializer do not start another field declaration.
    start, level, field_type = 0, 0, ''
    for index, word in enumerate([*parts, ',']):
        if word == ',' and not level:
            field = parts[start:index]
            if '=' in field:
                field = field[:field.index('=')]
            if field and field[-1].isidentifier():
                field_type = field_type or ''.join(field[:-1])
                if field_type:
                    fields.add(field[-1])
                    yield 'field', f'{field[-1]} : {field_type}'
            start = index + 1
        elif word in ('<', '(', '['):
            level += 1
        elif word in ('>', ')', ']') and level:
            level -= 1


def _analyze(tokens, current):
    """Read declarations at class scope. Exclude comments and literals from brace matching."""
    outline, folds, methods, stack, header = [], [], [], [], []
    fields, locals_ = set(), set()
    package = class_name = primary = ''
    for line, token, word in _declaration_tokens(tokens):
        if word not in ('{', '}', ';'):
            if (header and token == Name and (header[-1][1] in Keyword.Type or header[-1][2] == ']'
                    or header[-1][1] == Name and header[-1][2][:1].isupper())) and len(stack) >= 2:
                locals_.add(word)
            header.append((line, token, word))
            continue
        if word == '}':
            if stack:
                start, method = stack.pop()
                if line > start and stack:
                    folds.append(start)
                if method:
                    methods.append((method, line))
            header.clear()
            continue
        words = [w for _, _, w in header]
        declaration = words[:words.index('=')] if '=' in words else words
        members, method = (), None
        start = header[0][0] if header else line
        if words[:1] == ['package'] and len(words) > 1:
            package = ''.join(words[1:])
            members = [('package', package)]
        elif not stack and word == '{':
            class_name = next((w for _, t, w in header if t in Name.Class), '')
            if class_name:
                if not primary or 'public' in words:
                    primary = class_name
                members = [('class', class_name)]
        elif len(stack) == 1 and class_name:
            members = _members(words, locals_, fields)
        for kind, name in members:
            row = dict(kind=kind, name=name, depth=int(kind in ('method', 'field')), line=start,
                       static='static' in declaration, final='final' in declaration,
                       private='private' in declaration, main=False, selected=False)
            outline.append(row)
            if kind == 'method':
                method = row
                method['owner'] = class_name
                if name.startswith('main('):
                    next(r for r in reversed(outline) if r['kind'] == 'class')['main'] = True
        if word == '{':
            stack.append((line, method))
        header.clear()
    selected = None
    if current:
        selected = next(((m, end) for m, end in methods if m['line'] <= current <= end), None)
        if selected:
            selected[0]['selected'] = True
        else:
            for row in outline:
                row['selected'] = row['line'] == current
    return package, primary, outline, sorted(set(folds)), selected, locals_, fields


def _java(text, lexer, config):
    tokens = []
    line = 1
    for _, token, value in lexer.get_tokens_unprocessed(text):
        tokens.append((line, token, value))
        line += value.count('\n')
    package, class_name, outline, folds, selected, locals_, fields = _analyze(tokens, config['currentLine'])
    config.update(outline=outline, folds=folds)
    if selected:
        config['methodRange'] = [selected[0]['line'], selected[1]]
    code = [[]]
    for _, token, value in tokens:
        style = {'fg': '#000000'}
        if token in Keyword:
            style.update(fg='#7f0055', bold=True)
        elif token in Comment:
            style.update(fg='#3f7f5f')
        elif token in String:
            style.update(fg='#2a00ff')
        elif token in Name and (value in fields or token in Name.Attribute and (value.isupper() or value in ('out', 'err', 'in', 'length'))):
            style.update(fg='#0000c0')
            if value != 'length' and (value.isupper() or value in ('out', 'err', 'in')):
                style.update(italic=True, bold=True)
        elif token == Name and value in locals_:
            style.update(fg='#6a3e3e')
        for i, part in enumerate(value.split('\n')):
            if i:
                code.append([])
            if part:
                code[-1].append(dict(text=part, **style))
    if text.endswith('\n'):
        code.pop()
    config['code'] = code
    return package, class_name, selected[0] if selected else None


def _console(config):
    title = config['runName'] + ' [Java Application]'
    first = ''.join(span['text'] for span in config['console'][0])
    if re.match(r'^(?:<terminated> )?.+? \[Java Application\](?: |$)', first):
        title = first
        config['console'] = config['console'][1:] or [[]]
    config['consoleTitle'] = title


def configuration(plan, clock=None):
    req = plan.request
    config, source, lexer = panes(plan, _LIGHT, tree_rows=package_rows)
    view = config['view']
    if view == 'project':
        return config
    if req.variable and (source is None or plan.frame != 'workspace'):
        raise ValueError('--variable requires Eclipse Debug source and --frame workspace')
    if source is None and plan.frame == 'workspace':
        raise ValueError('Eclipse workspace requires --editor-input or --editor-text')
    config.update(variables=_variables(req.variable), outline=[], folds=[], methodRange=None, debugStack=[])
    package, class_name, method = '', '', None
    if source is not None:
        if lexer and 'java' in lexer.aliases:
            package, class_name, method = _java(source, lexer, config)
        else:
            config['code'] = styled_lines(source, _LIGHT, lexer=lexer)
        if class_name and not req.tabs and not (req.input if view == 'editor' else req.editor_input):
            config['tabs'] = [class_name + '.java']
            if not req.run_name:
                config['runName'] = class_name
        project_settings(config, req, None, rows=package_rows, source_root=PureWindowsPath('src', *package.split('.')))
    if view != 'editor':
        _console(config)
    if view == 'debug':
        stack = config['debugStack']
        stack.append(config['runName'] + ' [Java Application]')
        if method:
            class_name = method['owner']
        if class_name:
            stack.append('.'.join(filter(None, (package, class_name))))
        if req.current_line and class_name:
            reason = 'breakpoint at ' if req.current_line in config['breakpoints'] else ''
            stack.append(f'Thread [main] (Suspended ({reason}line {req.current_line} in {class_name}))')
            if method:
                signature = method['name'].split(' : ')[0]
                stack.append(f'{class_name}.{signature} line: {req.current_line}')
    return config
