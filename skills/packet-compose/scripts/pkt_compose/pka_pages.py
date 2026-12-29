"""从活动的可见说明页读取有序文本块。返回值含原句，供内存中的分析器使用。"""
from __future__ import annotations

from html.parser import HTMLParser
import re
import xml.etree.ElementTree as ET


_HEADINGS = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
_BLOCKS = {**dict.fromkeys(_HEADINGS, 'heading'), 'p': 'paragraph', 'div': 'paragraph',
           'li': 'item', 'pre': 'pre'}
_BREAKS = {'body', 'hr', 'ul', 'ol', 'dl', 'dt', 'dd', 'section', 'article', 'blockquote',
           'table', 'caption', 'thead', 'tbody', 'tfoot'}
_VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta',
         'param', 'source', 'track', 'wbr'}
_HIDDEN = {'head', 'title', 'script', 'style', 'noscript', 'template', 'iframe', 'comment'}
_HIDDEN_STYLE = re.compile(
    r'(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse)|'
    r'content-visibility\s*:\s*hidden|opacity\s*:\s*0(?:\.0+)?%?)\s*(?:!\s*important\s*)?(?:;|$)',
    re.I)
_LABEL = re.compile(
    r'(任务|步骤|part|task|step)(?![a-z])\s*'
    r'(\d+(?:[.．]\d+)*|[零〇一二三四五六七八九十百两]+|[IVXLCDM]+|[A-Z])'
    r'(?:\s*[.．、:：)）\-–—]\s*|\s+|$)(.*)', re.I)


def _hidden(tag, attrs):
    values = dict(attrs)
    return (tag in _HIDDEN or 'hidden' in values
            or (values.get('aria-hidden') or '').strip().lower() == 'true'
            or _HIDDEN_STYLE.search(values.get('style') or ''))


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks = []
        self.hidden = []
        self.kind = 'text'
        self.parts = []
        self.cells = None
        self.in_cell = False

    def _flush(self, next_kind='text'):
        # 行内标签可能切开单词、提示符甚至一条命令，先原位拼接再处理空白。
        text = ''.join(self.parts).replace('\xa0', ' ')
        self.parts.clear()
        if self.in_cell:
            self.cells.append(' '.join(text.split()))
            self.in_cell = False
        elif self.kind in ('text', 'pre'):
            self.blocks.extend(dict(kind=self.kind, text=line) for line in text.splitlines() if line.strip())
        elif text.strip():
            self.blocks.append(dict(kind=self.kind, text=' '.join(text.split())))
        self.kind = next_kind

    def _end_row(self):
        self._flush()
        if self.cells is not None:
            if any(self.cells):
                self.blocks.append(dict(kind='row', text='\t'.join(self.cells), cells=self.cells))
            self.cells = None

    def handle_data(self, data):
        if not self.hidden and (self.cells is None or self.in_cell):
            self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if self.hidden == ['head'] and (tag in _BLOCKS or tag in _BREAKS):
            self.hidden.clear()  # HTML 允许省略 </head>。
        if self.hidden or _hidden(tag, attrs):
            if tag not in _VOID:
                self.hidden.append(tag)
            return
        if tag == 'tr':
            self._end_row()
            self.cells = []
        elif tag in ('td', 'th'):
            self._flush()
            if self.cells is None:
                self.cells = []
            self.in_cell = True
        elif self.cells is not None:
            if tag == 'br' or tag in _BLOCKS or tag in _BREAKS:
                self.handle_data(' ')
        elif tag == 'br':
            self._flush(self.kind)
        elif self.kind == 'item' and tag == 'p':
            self.handle_data(' ')
        elif tag in _BLOCKS or tag in _BREAKS:
            self._flush(_BLOCKS.get(tag, 'text'))

    def handle_endtag(self, tag):
        if self.hidden:
            if tag in self.hidden:
                while self.hidden.pop() != tag:
                    pass
            return
        if tag in ('tr', 'table'):
            self._end_row()
        elif tag in ('td', 'th') and self.in_cell:
            self._flush()
        elif self.cells is not None:
            if tag in _BLOCKS or tag in _BREAKS:
                self.handle_data(' ')
        elif self.kind == 'item' and tag == 'p':
            self.handle_data(' ')
        elif tag in _BREAKS or _BLOCKS.get(tag) == self.kind:
            self._flush()

    def parse(self, page):
        # 常见的转义 HTML 和 CDATA 已由活动的 XML 解析器解开一层。
        # 若 PAGE 内嵌 XML 元素，只序列化子元素及其尾文，避免读到 PAGE 之后的内容。
        self.feed(page.text or '')
        for child in page:
            self.feed(ET.tostring(child, encoding='unicode', method='html'))
        self.close()
        self._end_row()
        return self.blocks


def _pages(root):
    for section in root:
        if section.tag == 'ACTIVITY':
            yield from section.findall('INSTRUCTIONS/PAGE')
        elif section.tag == 'INSTRUCTIONS':
            yield from section.findall('PAGE')


def extract(activity) -> dict:
    """按原稿顺序编号。PAGE 区间沿用活动索引的 XML 字节位置，右端点不包含。"""
    pages, tasks, steps, blocks = [], [], [], []
    task = step = None
    step_index = 0
    for number, page in enumerate(_pages(activity.root), 1):
        span = activity._span(page)
        pages.append(dict(page=number, node=span['id'], start=span['start'], end=span['end']))
        for index, block in enumerate(_Page().parse(page), 1):
            key = f'p{number}-b{index}'
            if block['kind'] not in ('pre', 'row'):
                label = _LABEL.fullmatch(block['text'].strip())
                if label:
                    block['kind'] = 'heading'
                    info = dict(number=label[2], title=label[3], page=number, block=key)
                    if label[1].lower() in ('步骤', 'step'):
                        step_index += 1
                        step = f'{task}-s{step_index}' if task else f's{step_index}'
                        steps.append(dict(id=step, task=task, **info))
                    else:
                        task = f't{len(tasks) + 1}'
                        step, step_index = None, 0
                        tasks.append(dict(id=task, **info))
            blocks.append(dict(id=key, page=number, task=task, step=step, **block))
    return dict(pages=pages, tasks=tasks, steps=steps, blocks=blocks)
