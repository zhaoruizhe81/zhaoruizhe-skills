"""对选中的 XML 片段做字节级编辑，保留模板中的属性、空白和未知字段。"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from xml.parsers import expat


def escape(value: str) -> bytes:
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", value):
        raise ValueError("invalid XML character in text")
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\r", "&#13;").encode())


def element(tag: str, value: str) -> bytes:
    return b"<" + tag.encode() + b">" + escape(value) + b"</" + tag.encode() + b">"


def one(parent: ET.Element, path: str, *, optional: bool = False) -> ET.Element | None:
    matches = parent.findall(path)
    if len(matches) > 1:
        raise ValueError(f"ambiguous {parent.tag}/{path}")
    if not matches and not optional:
        raise ValueError(f"missing {parent.tag}/{path}")
    return matches[0] if matches else None


def splice(data: bytes, changes: list[tuple[int, int, bytes]]) -> bytes:
    if not changes:
        return data
    parts = []
    pos = 0
    for start, end, replacement in sorted(changes, key=lambda item: item[:2]):
        if start < pos:
            raise ValueError("overlapping XML edits")
        parts.extend((data[pos:start], replacement))
        pos = end
    parts.append(data[pos:])
    return b"".join(parts)


_OPEN = re.compile(rb'''<(?:[^'"<>]|"[^"]*"|'[^']*')*>''')


class Document:
    """保留原始字节和每个 XML 元素的位置，避免重新序列化时改变原文。"""

    def __init__(self, data: bytes):
        self.data = data
        self.markup: list[tuple[str, int, int]] = []
        self._starts = {}
        self._ends = {}
        tree = ET.TreeBuilder()
        parser = expat.ParserCreate()

        def start(tag, attrs):
            self._starts[tree.start(tag, attrs)] = parser.CurrentByteIndex

        def end(tag):
            self._ends[tree.end(tag)] = parser.CurrentByteIndex

        def mark(kind, delimiter):
            start = parser.CurrentByteIndex
            self.markup.append((kind, start, data.index(delimiter, start) + len(delimiter)))

        def doctype(name, system, public, subset):
            if system is not None or public is not None or subset:
                raise ValueError('XML DTD subsets and external identifiers are not supported')
            # Expat fires this event at the closing > for a plain DOCTYPE.
            end = parser.CurrentByteIndex + 1
            self.markup.append(('doctype', data.rindex(b'<!DOCTYPE', 0, end), end))

        parser.StartElementHandler = start
        parser.EndElementHandler = end
        parser.CharacterDataHandler = tree.data
        parser.StartDoctypeDeclHandler = doctype
        parser.XmlDeclHandler = lambda *_: mark('declaration', b'?>')
        parser.CommentHandler = lambda *_: mark('comment', b'-->')
        parser.ProcessingInstructionHandler = lambda *_: mark('pi', b'?>')
        parser.StartCdataSectionHandler = lambda: mark('cdata', b']]>')
        try:
            parser.Parse(data, True)
            self.root = tree.close()
        except (expat.ExpatError, LookupError) as exc:
            raise ValueError(f"invalid XML fragment: {exc}") from exc
        finally:
            # 回调闭包引用 parser。逐台处理时及时释放上一台的树。
            parser.StartElementHandler = parser.EndElementHandler = None
            parser.StartDoctypeDeclHandler = parser.XmlDeclHandler = parser.CommentHandler = None
            parser.ProcessingInstructionHandler = parser.StartCdataSectionHandler = None

    def bounds(self, node: ET.Element) -> tuple[int, int, int, int]:
        """返回起点、内容起点、内容终点、终点。所有区间均为左闭右开。"""
        start, close = self._starts[node], self._ends[node]
        head = _OPEN.match(self.data, start)
        if head is None:
            raise ValueError(f'invalid XML byte offset at {start}')
        body = head.end()
        # 自闭合元素的结束事件落在 /> 之后，其余元素落在 </TAG> 之前。
        end = close if self.data[body - 2:body] == b"/>" else self.data.index(b">", close) + 1
        return start, body, close, end

    def raw(self, node: ET.Element) -> bytes:
        start, _, _, end = self.bounds(node)
        return self.data[start:end]

    def inner(self, node: ET.Element) -> bytes:
        _, body, close, _ = self.bounds(node)
        return self.data[body:close]


class Fragment(Document):
    """在单个设备、工作区或链路片段内记录局部编辑。"""

    def __init__(self, data: bytes):
        super().__init__(data)
        self.changes: list[tuple[int, int, bytes]] = []

    def replace(self, node: ET.Element, raw: bytes) -> None:
        start, _, _, end = self.bounds(node)
        self.changes.append((start, end, raw))

    def set_inner(self, node: ET.Element, raw: bytes) -> None:
        start, body, close, end = self.bounds(node)
        if close == end:
            if raw:
                head = self.data[start:body - 2].rstrip() + b">"
                self.replace(node, head + raw + b"</" + node.tag.encode() + b">")
        elif self.data[body:close] != raw:
            self.changes.append((body, close, raw))

    def set_text(self, node: ET.Element, value: str) -> None:
        if len(node):
            raise ValueError(f"expected scalar <{node.tag}>")
        if (node.text or "") == value:
            return
        if value:
            self.set_inner(node, escape(value))
        else:
            start, body, _, _ = self.bounds(node)
            self.replace(node, self.data[start:body - 1].rstrip() + b" />")

    def after(self, node: ET.Element, raw: bytes) -> None:
        end = self.bounds(node)[3]
        self.changes.append((end, end, raw))

    def append(self, node: ET.Element, raw: bytes) -> None:
        _, _, close, end = self.bounds(node)
        if close == end:
            self.set_inner(node, raw)
        else:
            self.changes.append((close, close, raw))

    def finish(self) -> bytes:
        return splice(self.data, self.changes)


_LINKS = re.compile(rb"<LINKS\b[^>]*?(?:/>|>.*?</LINKS>)", re.S)
_SCALARS = {
    "from": "FROM", "to": "TO", "length": "LENGTH",
    "from_dev_mem": "FROM_DEVICE_MEM_ADDR", "to_dev_mem": "TO_DEVICE_MEM_ADDR",
    "from_port_mem": "FROM_PORT_MEM_ADDR", "to_port_mem": "TO_PORT_MEM_ADDR",
    "functional": "FUNCTIONAL", "managed_in_rack": "IS_MANAGED_IN_RACK_VIEW",
    "geo_view_color": "GEO_VIEW_COLOR", "dce_dev": "DCEDEV", "dce_port": "DCEPORT",
}
_ENDPOINTS = ("from", "from_port", "to", "to_port")
_DCE = ("dce_dev", "dce_port")


def _section(xml: bytes):
    matches = list(_LINKS.finditer(xml))
    if len(matches) > 1:
        raise ValueError("ambiguous <LINKS> sections")
    match = matches[0] if matches else None
    section = Fragment(match.group()) if match else None
    links = section.root.findall("LINK") if section else []
    if len(links) != len(re.findall(rb"<LINK(?=[\s/>])", xml)):
        raise ValueError("ambiguous <LINK> outside <LINKS>")
    return match, section, links


def _fields(link: ET.Element):
    cable = one(link, "CABLE", optional=True)
    body = link if cable is None else cable
    nodes = {key: one(body, tag, optional=True) for key, tag in _SCALARS.items()}
    ports = body.findall("PORT")
    if (ports or nodes["from"] is not None or nodes["to"] is not None) and (
            len(ports) != 2 or nodes["from"] is None or nodes["to"] is None):
        raise ValueError("ambiguous LINK endpoints: expected FROM, TO and two PORT tags")
    nodes["from_port"] = ports[0] if ports else None
    nodes["to_port"] = ports[1] if len(ports) == 2 else None
    nodes["link_type"] = one(link, "TYPE", optional=True)
    nodes["cable_type"] = one(body, "TYPE", optional=True)
    return nodes


def _record(link: ET.Element, index: int) -> dict:
    row = {key: (node.text or "") if node is not None else ""
           for key, node in _fields(link).items()}
    # 旧 API 对没有内层 TYPE 的串口返回外层类型。保留这个读值，写回时不新增 TYPE。
    row["cable_type"] = row["cable_type"] or row["link_type"]
    row["_index"] = index
    return row


def dump_links(xml: bytes) -> list[dict]:
    """导出可编辑 JSON。_index 指向原稿中的链路，重排时随记录一起移动。"""
    _, _, links = _section(xml)
    return [_record(link, i) for i, link in enumerate(links)]


def _same_device(left: str, right: str, refs: dict | None) -> bool:
    # 独立 LINKS 片段和编辑时新引入的引用只能按字面匹配。
    return left == right or (refs is not None and left in refs and refs[left] is refs.get(right))


def _dce_side(row: dict, refs: dict | None) -> str:
    sides = [side for side in ("from", "to") if row[side + "_port"] == row["dce_port"]
             and _same_device(row[side], row["dce_dev"], refs)]
    if len(sides) != 1:
        raise ValueError(f"LINK {row['_index']}: DCE must match exactly one endpoint")
    return sides[0]


def _sync_dce(before: dict, changes: dict, nodes: dict, references) -> None:
    if not any(k in changes for k in _ENDPOINTS + _DCE):
        return
    if (before["link_type"].strip() != "eSerial" and before["cable_type"].strip() != "eSerial"
            and not any(before[k] or k in changes for k in _DCE)):
        return
    if any(nodes[k] is None or len(nodes[k]) or not before[k].strip() for k in _ENDPOINTS + _DCE):
        raise ValueError(f"LINK {before['_index']}: incomplete serial endpoints or DCE record")
    refs = references(before, changes)
    side = _dce_side(before, refs)
    if side in changes and not _same_device(changes[side], before["dce_dev"], refs):
        changes.setdefault("dce_dev", changes[side])
    if side + "_port" in changes:
        changes.setdefault("dce_port", changes[side + "_port"])
    # 显式填写的 DCE 也要与修改后的端点对应，不能静默修正冲突输入。
    _dce_side(before | changes, refs)


def _patch_link(raw: bytes, before: dict, row: dict, references) -> bytes:
    changes = {k: str(v) for k, v in row.items() if k != "_index" and str(v) != before.get(k)}
    if not changes:
        return raw
    part = Fragment(raw)
    nodes = _fields(part.root)
    _sync_dce(before, changes, nodes, references)
    for key, value in changes.items():
        node = nodes.get(key)
        if key in _ENDPOINTS + _DCE and (row.get(key, value) is None or not value.strip()):
            raise ValueError(f"empty link endpoint: {key}")
        if key == "link_type" or (key == "cable_type" and node is nodes["link_type"]):
            raise ValueError("changing the LINK medium requires a matching template")
        if node is None:
            raise ValueError(f"missing or unknown LINK field: {key}")
        part.set_text(node, value)
    return part.finish()


def _new_copper(row: dict) -> bytes:
    """兼容原有手写铜缆记录。其它介质需沿用各自模板，尤其串口 DCE。"""
    cable_type = row.get("cable_type", "eStraightThrough")
    if (row.get("link_type", "eCopper") != "eCopper"
            or cable_type not in ("eStraightThrough", "eCrossOver", "eRollOver")
            or row.get("dce_dev") or row.get("dce_port")):
        raise ValueError("non-copper links need a source template from dump_links()")
    if not all(row.get(key) is not None and str(row[key]).strip() for key in _ENDPOINTS):
        raise ValueError("missing link endpoint or port")
    fields = [("LENGTH", row.get("length", "1"))]
    modern = any(str(row[side]).startswith("save-ref-id:") for side in ("from", "to"))
    if modern or "functional" in row:
        fields.append(("FUNCTIONAL", row.get("functional", "true")))
    fields.extend([("FROM", row["from"]), ("PORT", row["from_port"]),
                   ("TO", row["to"]), ("PORT", row["to_port"])])
    fields.extend((tag, row.get(key, "0")) for key, tag in _SCALARS.items() if key.endswith("_mem"))
    fields.append(("GEO_VIEW_COLOR", row.get("geo_view_color", "#000000")))
    if modern or "managed_in_rack" in row:
        fields.append(("IS_MANAGED_IN_RACK_VIEW", row.get("managed_in_rack", "false")))
    fields.append(("TYPE", cable_type))
    return (b"<LINK><TYPE>eCopper</TYPE><CABLE>" +
            b"".join(element(tag, str(value)) for tag, value in fields) + b"</CABLE></LINK>")


def set_links(xml: bytes, links: list[dict]) -> bytes:
    """从原稿恢复每条链路的模板，只改指定字段。无索引的旧记录按端点精确匹配。"""
    match, section, nodes = _section(xml)
    if section is None:
        if not links:
            return xml
        raise ValueError("missing <LINKS>")
    refs = None
    unavailable = set()
    document = b"<PACKETTRACER5" in xml

    def references(before, changes):
        nonlocal refs
        if not document:
            return None
        if refs is None:
            from pkt_topology import device_references, parse_topology
            topology = parse_topology(xml)
            refs = device_references(topology, [])
            # 允许编辑期间引入全新引用，但不能把原稿中已知且无效的标识当成新设备。
            for dev in topology.devices:
                unavailable.update((str(dev["index"]), dev["save_ref_id"], dev["name"]))
            unavailable.difference_update(refs)
        for key in ("from", "to", "dce_dev"):
            if before[key] not in refs or changes.get(key) in unavailable:
                raise ValueError(f"LINK {before['_index']}: unknown or ambiguous {key} reference")
        return refs

    originals = [_record(node, i) for i, node in enumerate(nodes)]
    by_endpoints = {}
    for i, row in enumerate(originals):
        by_endpoints.setdefault(tuple(row[k] for k in _ENDPOINTS), []).append(i)
    used = set()
    replacements = []
    for row in links:
        if "_index" in row:
            idx = row["_index"]
        else:
            matches = by_endpoints.get(tuple(str(row.get(k, "")) for k in _ENDPOINTS), [])
            if len(matches) > 1:
                raise ValueError("ambiguous link endpoints; keep _index from dump_links()")
            if not matches:
                if originals and "link_type" not in row:
                    raise ValueError("unknown link; keep _index or specify link_type for a new cable")
                replacements.append(_new_copper(row))
                continue
            idx = matches[0]
        if type(idx) is not int or not 0 <= idx < len(nodes) or idx in used:
            raise ValueError(f"invalid or repeated link _index: {idx!r}")
        used.add(idx)
        replacements.append(_patch_link(section.raw(nodes[idx]), originals[idx], row, references))

    for i, node in enumerate(nodes):
        replacement = replacements[i] if i < len(replacements) else b""
        if replacement != section.raw(node):
            section.replace(node, replacement)
    if len(replacements) > len(nodes):
        section.append(section.root, b"".join(replacements[len(nodes):]))
    if not section.changes:
        return xml
    return xml[:match.start()] + section.finish() + xml[match.end():]
