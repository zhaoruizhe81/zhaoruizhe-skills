"""Convert notebook rich output to inert text nodes and checked image data URLs."""
import base64
import warnings
import zlib
from html.parser import HTMLParser
from io import BytesIO

from PIL import Image

from ..core import limits


_TABLE = {'table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td'}
_INLINE = {'em', 'strong', 's', 'del', 'code', 'br', 'a', 'span', 'sub', 'sup', 'b', 'i'}
_TABLE_TAGS = _TABLE | _INLINE | {'p'}
_TEXT_TAGS = _INLINE | {'p', 'td', 'th'}
_TAGS = _TABLE_TAGS | {'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'pre', 'blockquote', 'ul', 'ol', 'li', 'hr'}
_IGNORE = {'head', 'script', 'style', 'template', 'noscript', 'iframe', 'object', 'svg',
           'math', 'canvas', 'video', 'audio', 'textarea', 'title'}
_VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}


def _node(tag, *children):
    return {'tag': tag, 'children': list(children)}


def _markdown(tokens):
    nodes = []
    stack = [nodes]
    for token in tokens:
        if token.hidden:
            continue
        children = stack[-1]
        if token.nesting and token.tag in _TAGS:
            if token.nesting == -1:
                stack.pop()
                continue
            node = _node(token.tag)
            if token.tag == 'ol' and (start := token.attrGet('start')) is not None:
                node['attrs'] = {'start': int(start)}
            children.append(node)
            stack.append(node['children'])
        elif token.type == 'inline':
            children.extend(_markdown(token.children or []))
        elif token.type in ('code_block', 'fence'):
            children.append(_node('pre', _node('code', token.content)))
        elif token.type == 'code_inline':
            children.append(_node('code', token.content))
        elif token.type in ('hardbreak', 'hr'):
            children.append(_node(token.tag))
        elif token.type == 'softbreak':
            children.append('\n')
        elif token.type == 'image':
            children.append(token.content or '[图片]')
        elif token.content:
            children.append(token.content)
    return nodes


def markdown_nodes(text: str) -> list:
    from markdown_it import MarkdownIt

    parser = MarkdownIt('commonmark', {'html': False}).enable(['table', 'strikethrough'])
    return _markdown(parser.parse(text))


class _TableParser(HTMLParser):
    """Keep tables and trailing labels, discarding wrappers and active subtrees."""

    def __init__(self):
        super().__init__()
        self.nodes = []
        self.stack = []
        self.ignored = []

    def handle_starttag(self, tag, attrs):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.append(tag)
            return
        if tag in _IGNORE or (tag not in _VOID and 'hidden' in dict(attrs)):
            self.ignored.append(tag)
            return
        if tag not in _TABLE_TAGS or (not self.nodes and tag != 'table'):
            return
        if len(self.stack) >= 64:
            if tag not in _VOID:
                self.ignored.append(tag)
            return
        node = _node(tag)
        if tag in ('th', 'td'):
            spans = {key: int(val) for key, val in attrs if key in ('colspan', 'rowspan')
                     and val and len(val) <= 5 and val.isascii() and val.isdecimal() and int(val) > 0}
            if spans:
                node['attrs'] = spans
        self._append(node)
        if tag != 'br':
            self.stack.append(node)

    def handle_endtag(self, tag):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
            return
        for index in reversed(range(len(self.stack))):
            if self.stack[index]['tag'] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.ignored or not self.nodes:
            return
        if data.strip() or (self.stack and self.stack[-1]['tag'] in _TEXT_TAGS):
            self._append(data)

    def _append(self, child):
        target = self.stack[-1]['children'] if self.stack else self.nodes
        target.append(child)


def html_table_nodes(text: str) -> list:
    parser = _TableParser()
    parser.feed(text)
    parser.close()
    return parser.nodes


_FORMATS = {'image/png': 'PNG', 'image/jpeg': 'JPEG'}
_TRAILERS = {'PNG': b'\x00\x00\x00\x00IEND\xaeB`\x82', 'JPEG': b'\xff\xd9'}


def _check_png_rows(raw, width, height):
    # Pillow may fill missing rows when a valid zlib stream ends too early.
    bits = raw[24] * {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[raw[25]]
    passes = [(0, 0, 1, 1)]
    if raw[28]:  # Adam7 passes: starting column, row and their strides.
        passes = [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
                  (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)]
    remaining = 0
    for x, y, dx, dy in passes:
        columns = len(range(x, width, dx))
        if columns:
            remaining += len(range(y, height, dy)) * (1 + (columns * bits + 7) // 8)

    stream = zlib.decompressobj()
    pos = 8
    while raw[pos + 4:pos + 8] != b'IEND' and pos < len(raw):
        end = pos + 8 + int.from_bytes(raw[pos:pos + 4], 'big')
        if raw[pos + 4:pos + 8] == b'IDAT':
            for start in range(pos + 8, end, 65536):
                data = raw[start:min(start + 65536, end)]
                while data:
                    remaining -= len(stream.decompress(data, 65536))
                    if remaining < 0 or stream.unused_data:
                        raise ValueError('excess PNG pixel data')
                    data = stream.unconsumed_tail
        pos = end + 4
    if remaining or not stream.eof:
        raise ValueError('incomplete PNG pixel data')


def image_output(mime: str, value: str, metadata: dict) -> dict:
    if not isinstance(mime, str) or mime not in _FORMATS or not isinstance(value, str):
        raise ValueError('expected a base64 PNG or JPEG notebook image')
    if not isinstance(metadata, dict) or not isinstance(metadata.get(mime, {}), dict):
        raise ValueError('invalid notebook image metadata')
    size = {k: v for k, v in metadata.get(mime, {}).items() if k in ('width', 'height')}
    limits.check_canvas(size.get('width', 1), size.get('height', 1), gui=True)

    if len(value) > limits.MAX_INPUT_BYTES:
        raise ValueError(f'base64 notebook image too large (max {limits.MAX_INPUT_BYTES} bytes)')
    encoded = value.encode('ascii').translate(None, b' \t\r\n\v\f')
    raw = base64.b64decode(encoded, validate=True)
    if not raw or base64.b64encode(raw) != encoded:
        raise ValueError('invalid base64 notebook image')
    return {'kind': 'image', 'src': image_url(mime, raw, encoded), **size}


def image_url(mime, raw, encoded=None):
    """Check local bytes directly. Reuse the canonical encoding for notebook output."""
    fmt = _FORMATS[mime]
    # Pillow can accept a PNG with the final IEND checksum missing.
    if not raw.endswith(_TRAILERS[fmt]):
        raise ValueError(f'invalid {mime} notebook image trailer')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=[fmt]) as image:
                if image.format != fmt:
                    raise ValueError('notebook image format mismatch')
                limits.check_canvas(*image.size, gui=True)
                image.verify()
                if fmt == 'PNG':
                    _check_png_rows(raw, *image.size)
            # verify() checks the container. Reopen to catch truncated pixel data too.
            with Image.open(BytesIO(raw), formats=[fmt]) as image:
                image.load()
    except (OSError, SyntaxError, zlib.error, Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise ValueError(f'invalid {mime} notebook image') from exc
    if encoded is None:
        encoded = base64.b64encode(raw)
    return f'data:{mime};base64,{encoded.decode("ascii")}'
