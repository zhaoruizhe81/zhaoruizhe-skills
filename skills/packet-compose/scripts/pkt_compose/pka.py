"""PKA 活动的只读结构、原格式往返和独立复核。"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from pathlib import Path
import re

import pkt_core
from pkt_edit import Document, one

from .files import publish_file


_NETWORKS = {'PACKETTRACER', 'PACKETTRACER5'}
_ROOTS = {name + '_ACTIVITY' for name in _NETWORKS}
_TREES = ('COMPARISONS', 'INITIALSETUP', 'LOCKINGTREE')
_SECTIONS = {
    'VERSION': 'version', 'COMPARISONS': 'comparisons', 'INITIALSETUP': 'initial_setup',
    'LOCKINGTREE': 'locking_tree', 'OPTIONS': 'options', 'ACTIVITY': 'activity',
    'VARIABLE_MANAGER': 'variables', 'INSTRUCTIONS': 'instructions',
}


def _kind(tag):
    if tag in _NETWORKS:
        return 'snapshot'
    if tag.endswith('FEEDBACK'):
        return 'feedback'
    return _SECTIONS.get(tag, 'unknown')


def _version(parent, *, optional=False):
    field = one(parent, 'VERSION', optional=optional)
    if field is None:
        return None
    value = (field.text or '').strip()
    if len(field) or not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}', value):
        raise ValueError(f'{parent.tag}/VERSION 格式无效')
    return value


def _path(path):
    path = Path(path)
    if path.suffix.lower() != '.pka':
        raise ValueError(f'活动文件须为 .pka，收到 {path}')
    return path


class Activity(Document):
    """完整容器和 XML 元素视图。元素编号为本次原稿中的先序位置。"""

    def __init__(self, raw: bytes):
        self.container = pkt_core.decode_bytes(raw)
        self.xml = self.container.xml
        # PT 4.1 在根标签和换行之后另存一个 NUL，仅从解析视图中去掉。
        view = self.xml.removesuffix(b'\x00')
        if b'\x00' in view:
            raise ValueError('PKA XML 内部或末尾有多余的 NUL')
        super().__init__(view)
        # pkt_core 的快速根标签探测可能返回 XML 声明或注释，使用实际解析的根。
        if self.root.tag not in _ROOTS:
            raise ValueError(f'预期 PKA 活动根元素，实际为 {self.root.tag}')
        self.version = _version(self.root)
        self.snapshots = tuple(node for node in self.root if node.tag in _NETWORKS)
        if not self.snapshots:
            raise ValueError('活动中缺少网络快照')
        for snapshot in self.snapshots:
            _version(snapshot, optional=True)
            network = one(snapshot, 'NETWORK')
            one(network, 'DEVICES')
            one(network, 'LINKS')
        self.elements = tuple(self.root.iter())
        self._ids = {node: idx for idx, node in enumerate(self.elements)}

    def identity(self):
        return {
            'format': self.container.format_name, 'root': self.root.tag, 'version': self.version,
            'bytes': len(self.container.raw), 'sha256': sha256(self.container.raw).hexdigest(),
            'xml_bytes': len(self.xml), 'xml_sha256': sha256(self.xml).hexdigest(),
            'trailing_nul': len(self.xml) != len(self.data), 'element_count': len(self.elements),
        }

    def _span(self, node):
        start, _, _, end = self.bounds(node)
        return {'id': self._ids[node], 'tag': node.tag, 'start': start, 'end': end}

    def _section(self, node):
        return dict(self._span(node), kind=_kind(node.tag), elements=sum(1 for _ in node.iter()),
                    sha256=sha256(self.raw(node)).hexdigest())

    def _snapshot(self, node, index):
        devices = node.findall('NETWORK/DEVICES/DEVICE')
        types = (device.find('ENGINE/TYPE') for device in devices)
        models = Counter(t.get('model', 'unknown') if t is not None else 'unknown' for t in types)
        return dict(self._span(node), index=index, version=_version(node, optional=True),
                    devices=len(devices), models=dict(models), links=len(node.findall('NETWORK/LINKS/LINK')),
                    role=None)

    def nodes(self):
        """迭代平面索引，重复标签按同一父节点下的出现顺序编号。"""
        parents = {self.root: (None, 1)}
        for idx, node in enumerate(self.elements):
            parent, occurrence = parents.pop(node)
            start, body, close, end = self.bounds(node)
            yield {'id': idx, 'parent': parent, 'tag': node.tag, 'occurrence': occurrence,
                   'start': start, 'content_start': body, 'content_end': close, 'end': end,
                   'attributes': list(node.attrib), 'children': len(node),
                   'text_chars': len(node.text or ''), 'tail_chars': len(node.tail or '')}
            seen = Counter()
            for child in node:
                seen[child.tag] += 1
                parents[child] = (idx, seen[child.tag])

    def inspect(self, *, tree=False):
        """报告只列结构和必要元数据，不抄录正文、配置或访问口令。"""
        sections = [self._section(child) for child in self.root]
        pages = [dict(self._span(page), chars=sum(len(s) for s in page.itertext()))
                 for block in self.root if block.tag in ('ACTIVITY', 'INSTRUCTIONS')
                 for page in block.findall('INSTRUCTIONS/PAGE' if block.tag == 'ACTIVITY' else 'PAGE')]
        result = dict(self.identity(), kind='activity', sections=sections,
                      tag_count=len({node.tag for node in self.elements}),
                      snapshots=[self._snapshot(s, i) for i, s in enumerate(self.snapshots, 1)],
                      instructions={'pages': pages},
                      tree_counts={tag: sum(1 for s in self.root.findall(tag) for _ in s.iter('NODE'))
                                   for tag in _TREES},
                      unknown_sections=[s['id'] for s in sections if s['kind'] == 'unknown'])
        if tree:
            result['nodes'] = list(self.nodes())
            result['markup'] = [{'kind': k, 'start': start, 'end': end} for k, start, end in self.markup]
        return result

    def locate(self, offset):
        """按原始 XML 的字节位置定位最深元素，区分同名兄弟节点。"""
        node = self.root
        start, _, _, end = self.bounds(node)
        if offset < start:
            return 'before-root'
        if offset >= end:
            return 'after-root' if offset < len(self.xml) else 'eof'
        path = [node.tag]
        while True:
            counts = Counter()
            for child in node:
                counts[child.tag] += 1
                start, _, _, end = self.bounds(child)
                if start <= offset < end:
                    node = child
                    path.append(f'{child.tag}[{counts[child.tag]}]')
                    break
            else:
                return '/' + '/'.join(path)


def read_activity(path) -> Activity:
    return Activity(_path(path).read_bytes())


def _compare(left: Activity, right: Activity, *, exact):
    same_format = left.container.format_name == right.container.format_name
    same_bytes = left.container.raw == right.container.raw
    same_xml = left.xml == right.xml
    differences = []
    if not same_format:
        differences.append({'field': 'format'})
    if not same_xml:
        pos = next((i for i, (a, b) in enumerate(zip(left.xml, right.xml)) if a != b),
                   min(len(left.xml), len(right.xml)))
        differences.append({'field': 'xml', 'offset': pos,
                            'source': left.locate(pos), 'result': right.locate(pos)})
    if exact and not same_bytes:
        differences.append({'field': 'bytes'})
    return {'ok': not differences, 'exact_required': exact, 'same_bytes': same_bytes,
            'same_format': same_format, 'same_xml': same_xml, 'differences': differences,
            'source': left.identity(), 'result': right.identity()}


def verify(source, other, *, exact=False):
    """两份文件分别从磁盘解码。默认逐字节核对完整载荷和容器类型。"""
    return _compare(read_activity(source), read_activity(other), exact=exact)


def roundtrip(source, output, *, repack=False):
    """既不修改 XML，也不由解析树重建 XML。校验暂存件后独占发布。"""
    source, output = _path(source), _path(output)
    original = read_activity(source)

    def stage(path):
        container = original.container
        payload = pkt_core.encode_bytes(original.xml, container.format_name) if repack else container.raw
        path.write_bytes(payload)
        result = _compare(original, read_activity(path), exact=not repack)
        if not result['ok']:
            raise ValueError(f"暂存件回读不一致，已停止另存 {result['differences']}")
        if source.read_bytes() != container.raw:
            raise ValueError('另存期间原稿发生变化，已停止发布')
        return result

    report = publish_file(output, stage)
    return dict(report, output=str(output), mode='repack' if repack else 'copy')
