"""Decode source bytes once and distinguish literal examples from terminal control data."""
import locale
import re
from dataclasses import dataclass

from pygments.lexer import Lexer
from pygments.lexers import TextLexer, get_lexer_by_name, get_lexer_for_filename
from pygments.util import ClassNotFound

from ..core.limits import read_bytes
from ..sql_split import split_sql, split_tsql


LOG_VIEWS = ('terminal', 'run', 'debug', 'build')


def read_source_text(path):
    data = read_bytes(path)
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16')
    for encoding in ('utf-8-sig', locale.getpreferredencoding(False), 'gb18030', 'utf-16'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f'could not decode text file: {path}')


def inputs(request, *, ssms_query=False):
    """Validate statement/result pairing now, but let the renderer open one result at a time."""
    if request.sql_file:
        splitter = split_tsql if ssms_query else split_sql
        statements = splitter(read_source_text(request.sql_file))
        if request.result and len(request.result) != len(statements):
            raise ValueError(f'expected one --result for each of {len(statements)} statements')
        for index, statement in enumerate(statements, 1):
            yield index, statement, request.result[index - 1:index]
    else:
        if len(request.result) > 1 and request.view != 'query' and not ssms_query:
            raise ValueError('multiple --result files require --sql-file')
        raw = read_source_text(request.input) if request.input else request.text or ''
        yield None, raw, request.result


ESCAPES = {r'\u001b': '\x1b', r'\x1b': '\x1b', r'\033': '\x1b', r'\e': '\x1b', r'\b': '\b',
           r'\t': '\t', r'\n': '\n', r'\r': '\r', '\\\\': '\\'}
ESCAPE_PATTERN = re.compile('|'.join(map(re.escape, ESCAPES)))
ANSI_PREFIX = re.compile(r'(?<!\\)\\(?:033|x1[bB]|u001[bB]|e)(?=\[[0-9;:]*[mK])')
ANSI_CONTROL = re.compile(r'\x1b\[[0-9;:]*[mK]|\x08|\r(?!\n)')


def prepare_text(text, *, ansi=False, decode=False):
    # A single pass keeps escaped backslashes literal. Never expand paths implicitly.
    if decode:
        text = ESCAPE_PATTERN.sub(lambda m: ESCAPES[m[0]], text)
    elif ansi:
        text = ANSI_PREFIX.sub('\x1b', text)
    return text.replace('\r\n', '\n')


def source_lexer(name, path, text):
    options = dict(stripnl=False, ensurenl=False, tabsize=0)
    try:
        if name:
            return get_lexer_by_name(name, **options)
        if path:
            return get_lexer_for_filename(path.name, text, **options)
    except ClassNotFound:
        if name:
            raise ValueError(f'unsupported lexer: {name}') from None


@dataclass(frozen=True)
class TextSource:
    text: str
    lexer: Lexer | None
    ansi: bool
    diagnostics: bool


def classify(raw, request, default_lexer=None):
    text = prepare_text(raw, ansi=request.ansi, decode=request.decode_escapes)
    lexer = None
    if not (request.ansi or request.plain_text or request.view in LOG_VIEWS):
        lexer = source_lexer(request.lexer or default_lexer, request.input, text)
    plain = lexer is None or isinstance(lexer, TextLexer)
    auto = not (request.lexer or request.plain_text or request.ansi or request.view == 'editor'
                or request.sql_file or request.layout)
    ansi = request.ansi
    if auto and (ANSI_CONTROL.search(text) or (plain and ANSI_PREFIX.search(text))):
        ansi, lexer = True, None
        if not request.decode_escapes:
            text = prepare_text(text, ansi=True)
    diagnostics = auto and plain and not ansi and request.view != 'terminal'
    return TextSource(text, lexer, ansi, diagnostics)
