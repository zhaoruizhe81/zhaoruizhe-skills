"""Read static template references without executing a plugin or starting Chromium."""
import re
from html.parser import HTMLParser
from itertools import accumulate
from urllib.parse import unquote, urlsplit


def reference(source, value):
    """Resolve a URL in the virtual /<plugin>/, /components/, /vendor/ tree."""
    value = value.strip()
    if value.startswith('#') or value.lower().startswith('data:'):
        return None
    url = urlsplit(value)
    path = unquote(url.path, errors='strict')
    if (url.scheme or url.netloc or not path or path.startswith('/') or '\\' in path
            or any(ord(c) < 32 for c in value)):
        raise ValueError(f'{source}: expected a relative offline resource, got {value!r}')
    parts = source.split('/')[:-1]
    for part in path.split('/'):
        if part == '..':
            if not parts:
                raise ValueError(f'{source}: resource outside package {value!r}')
            parts.pop()
        elif part not in ('', '.'):
            parts.append(part)
    name = '/'.join(parts)
    if not name.startswith((source.partition('/')[0] + '/', 'components/', 'vendor/')):
        raise ValueError(f'{source}: resource outside package {value!r}')
    return name


_CSS = re.compile(r'''/\*.*?\*/|(?:url\(\s*|@import\s+(?!url\())(?:"([^"]*)"|'([^']*)'|([^\s)'";]+))''',
                  re.I | re.S)
_JS = re.compile(r'''/\*.*?\*/|//[^\n]*|(?:\bimport\s*\(?\s*|\bfrom\s+|\bnew\s+URL\(\s*|\.src\s*=\s*)'''
                 r'''["']([^"'\n]+)["'](?![ \t]*\+)''', re.S)


def static_urls(text, kind):
    if kind == 'style':
        lower = text.lower()
        if 'url(' not in lower and '@import' not in lower:
            return
        pattern = _CSS
    else:
        if not any(token in text for token in ('import', ' from ', 'new URL', '.src')):
            return
        pattern = _JS
    for match in pattern.finditer(text):
        if match.lastindex:
            yield match[match.lastindex]


class TemplateSource(HTMLParser):
    def __init__(self, source, html):
        super().__init__()
        self.source = source
        self.html = html
        self.refs = set()
        self.tags = []
        self.lines = list(accumulate((len(line) + 1 for line in html.split('\n')), initial=0))
        try:
            self.feed(html)
            self.close()
        except AssertionError as exc:
            raise ValueError(f'{source}: invalid HTML: {exc}') from None

    def _record(self, url):
        name = reference(self.source, url)
        if name:
            self.refs.add(name)
        return name

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'base' and 'href' in attrs:
            raise ValueError(f'{self.source}: base href changes the offline resource root')
        if 'style' in attrs:
            for url in static_urls(attrs['style'] or '', 'style'):
                self._record(url)
        if 'srcset' in attrs:
            for url in re.findall(r'(?:^|,)\s*((?:data:[^,]*,)?[^,\s]+)', attrs['srcset'] or ''):
                self._record(url)
        for key in ('src', 'href', 'xlink:href', 'poster', 'data'):
            if key not in attrs or (key == 'data' and tag != 'object') or (key == 'href' and tag == 'a'):
                continue
            name = self._record(attrs[key] or '')
            if not name or not name.startswith(('components/', 'vendor/')):
                continue
            if tag == 'script' or (tag == 'link' and (attrs.get('rel') or '').lower() == 'stylesheet'):
                line, column = self.getpos()
                start = self.lines[line - 1] + column
                end = start + len(self.get_starttag_text())
                if tag == 'script':
                    closing = re.compile(r'\s*</script\s*>', re.I).match(self.html, end)
                    if not closing or 'async' in attrs:
                        raise ValueError(f'{self.source}: expected an ordered shared script tag for {name}')
                    end = closing.end()
                self.tags.append((start, end, name, 'defer' in attrs))

    def handle_data(self, data):
        if self.cdata_elem in ('style', 'script'):
            for url in static_urls(data, self.cdata_elem):
                self._record(url)

    def render(self, graph):
        """Insert prerequisites at the first point of use, preserving unrelated markup."""
        loaded = set()
        parts = []
        # A synchronous consumer cannot use an earlier tag that still waits for DOMContentLoaded.
        sync = {name for _, _, name, defer in self.tags if not defer and name.endswith('.js')}
        for name in reversed(graph):
            if name in sync:
                sync.update(graph[name])

        def emit(name, defer, original=None):
            if name in loaded:
                return
            if defer and name in sync:
                defer, original = False, None
            for dep in graph[name]:
                emit(dep, defer)
            if original is not None:
                parts.append(original)
            elif name.endswith('.css'):
                parts.append(f'<link rel="stylesheet" href="/{name}">')
            elif name.endswith('.js'):
                attr = ' defer' if defer else ''
                parts.append(f'<script{attr} src="/{name}"></script>')
            loaded.add(name)

        cursor = 0
        for start, end, name, defer in self.tags:
            parts.append(self.html[cursor:start])
            emit(name, defer, self.html[start:end])
            cursor = end
        parts.append(self.html[cursor:])
        return ''.join(parts)
