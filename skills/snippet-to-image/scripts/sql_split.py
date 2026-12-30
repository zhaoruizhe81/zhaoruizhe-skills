"""Split SQL source for display without executing or reformatting it."""
import re


_DIRECTIVE = re.compile(r'[ \t]*delimiter(?=\s|$)([^\r\n]*)(?:\r\n?|\n|$)', re.IGNORECASE)
_LINE = re.compile(r'[^\r\n]*')
_BLOCK_MARK = re.compile(r'/\*|\*/')
_DOLLAR = re.compile(r'(?<![\w$])\$(?:[^\W\d]\w*)?\$')
_GO = re.compile(r'[ \t]*go(?:[ \t]+[1-9][0-9]*)?[ \t]*(?:--[^\r\n]*)?(?:\r\n?|\n|$)', re.I)


def _quoted_end(text, start):
    quote = text[start]
    i = start + 1
    while i < len(text):
        if text[i] == '\\' or text.startswith(quote * 2, i):
            i += 2
        elif text[i] == quote:
            return i + 1
        else:
            i += 1
    raise ValueError(f'Unterminated SQL quote {quote} at offset {start}')


def _comment_end(text, start):
    depth = 1
    for mark in _BLOCK_MARK.finditer(text, start + 2):
        depth += 1 if mark[0] == '/*' else -1
        if depth == 0:
            return mark.end()
    raise ValueError(f'Unterminated SQL block comment at offset {start}')


def split_tsql(text: str) -> list[str]:
    """One image per GO batch. GO n never replays the same batch n times."""
    text = text.removeprefix('\ufeff')
    batches = []
    start = i = 0
    sql = False
    while i < len(text):
        if (i == 0 or text[i - 1] in '\r\n') and (match := _GO.match(text, i)):
            if sql:
                batches.append(text[start:i].strip())
            sql = False
            start = i = match.end()
        elif text.startswith('--', i):
            i = _LINE.match(text, i).end()
        elif text.startswith('/*', i):
            i = _comment_end(text, i)
        elif text[i] in "['\"":
            # SQL Server escapes a closing delimiter by doubling it. Backslashes are literal.
            end = ']' if text[i] == '[' else text[i]
            sql = True
            i += 1
            while True:
                i = text.find(end, i)
                if i < 0:
                    raise ValueError('Unterminated T-SQL string or identifier')
                i += 1
                if not text.startswith(end, i):
                    break
                i += 1
        else:
            sql |= not text[i].isspace()
            i += 1
    if sql:
        batches.append(text[start:].strip())
    if not batches:
        raise ValueError('No T-SQL batches found')
    return batches


def split_sql(text: str) -> list[str]:
    """Keep source terminators and leading comments, omitting DELIMITER lines."""
    text = text.removeprefix('\ufeff')
    statements = []
    prefix = []
    delimiter = ';'
    has_sql = False
    start = i = 0
    while i < len(text):
        if i == 0 or text[i - 1] in '\r\n':
            directive = _DIRECTIVE.match(text, i)
            if directive:
                if has_sql:
                    raise ValueError(f'Missing SQL terminator {delimiter!r} before DELIMITER')
                delimiter = directive[1].strip()
                if not delimiter or '\\' in delimiter or len(delimiter.split()) != 1:
                    raise ValueError(f'Invalid DELIMITER at offset {i}')
                prefix.append(text[start:i])
                start = i = directive.end()
                continue

        # A custom terminator such as $$ or // takes priority over SQL tokens.
        if text.startswith(delimiter, i):
            i += len(delimiter)
            if has_sql:
                statements.append((''.join(prefix) + text[start:i]).strip())
            prefix.clear()
            has_sql = False
            start = i
        elif text[i].isspace():
            i += 1
        elif text.startswith(('--', '#'), i):
            i = _LINE.match(text, i).end()
        elif text.startswith('/*', i):
            i = _comment_end(text, i)
        else:
            has_sql = True
            if text[i] in "'\"`":
                i = _quoted_end(text, i)
            elif text[i] == '$' and (tag := _DOLLAR.match(text, i)):
                end = text.find(tag[0], tag.end())
                if end < 0:
                    raise ValueError(f'Unterminated dollar quote {tag[0]} at offset {i}')
                i = end + len(tag[0])
            else:
                i += 1

    if has_sql:
        if delimiter != ';':
            raise ValueError(f'Missing SQL terminator {delimiter!r} at end of input')
        statements.append((''.join(prefix) + text[start:]).strip())
    if not statements:
        raise ValueError('No SQL statements found')
    return statements
