"""Copy top-level Viewer groups into new SPVs, retaining native detail members.

Group numbers are zero-based across the input files in argument order. Examples:
    edit([a, b], merged, {})
    edit([a], subset, {'select': [2, 0], 'titles': {'2': 'Results'}})
    edit([a], folder, {'delete': [1], 'order': [2, 0], 'split': True})
    edit([a], revised, {'labels': {'0': 'Section A'}, 'texts': {'0': 'Note'}})
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from html import escape
from pathlib import Path
from xml.dom import minidom
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from .errors import AppError
from .spv import (
    _MANIFEST,
    _MAX_MEMBER,
    _MAX_MEMBERS,
    _MAX_TOTAL,
    _MAX_XML,
    _PATHS,
    _STRUCTURE,
    _XML,
    _check,
    inspect_spv,
)
from .spv_write import _INVALID_XML


@dataclass
class _Group:
    origin: int
    path: Path
    position: int
    items: list[dict]

    @property
    def source(self):
        return self.items[0]["source"]

    @property
    def references(self):
        return [v for item in self.items for v in item["references"].values()]

    def summary(self, index):
        head = self.items[0]
        return dict(
            index=index,
            source=self.source,
            label=head["label"],
            procedure=head["procedure"],
            items=self.items,
        )


def _load(path, origin):
    inventory = inspect_spv(path)
    positions = Counter()
    groups = []
    for item in inventory["items"][1:]:
        if item["depth"] == 1:
            source = item["source"]
            groups.append(_Group(origin, path, positions[source], []))
            positions[source] += 1
        groups[-1].items.append(item)
    structures = {name for name in inventory["members"] if _STRUCTURE.fullmatch(name)}
    details = (
        {name for name in inventory["members"] if not name.endswith("/")} - structures - {_MANIFEST}
    )
    unknown = details - {ref for group in groups for ref in group.references}
    return groups, inventory, sorted(unknown | (structures - positions.keys()))


def outline(path: Path) -> dict:
    """List top-level groups. Nested item indices match inspect_spv for this file."""
    groups, inventory, unused = _load(Path(path), 0)
    return dict(
        path=str(path),
        groups=[g.summary(i) for i, g in enumerate(groups)],
        counts=inventory["counts"],
        warnings=inventory["warnings"],
        unassigned=unused,
    )


def _require(condition, message):
    if not condition:
        raise AppError(2, message)


def _plan(params, count):
    allowed = {"select", "delete", "order", "split", "titles", "labels", "texts"}
    _require(isinstance(params, dict) and params.keys() <= allowed, "SPV 编辑参数须为对象且字段须已知")
    _require(type(params.get("split", False)) is bool, "split 需要布尔值")

    def indices(key, default):
        values = params.get(key, default)
        _require(
            isinstance(values, list)
            and all(type(i) is int and 0 <= i < count for i in values)
            and len(set(values)) == len(values),
            f"{key} 需要不重复的有效组号数组（从 0 起）",
        )
        return values

    selected = indices("select", list(range(count)))
    deleted = set(indices("delete", []))
    _require(deleted <= set(selected), "delete 包含未选中的组")
    kept = [i for i in selected if i not in deleted]
    order = indices("order", kept)
    _require(order and set(order) == set(kept), "至少保留一组，order 须列出所有保留组")
    changes = {str(i): {} for i in order}
    for key in ("labels", "titles", "texts"):
        mapping = params.get(key, {})
        _require(isinstance(mapping, dict), f"{key} 需要组号到字符串的映射")
        for index, text in mapping.items():
            _require(index in changes, f"{key} 需要以保留组的原组号字符串为键")
            _require(
                isinstance(text, str)
                and text.strip()
                and not _INVALID_XML.search(text)
                and len(text) <= _MAX_XML,
                f"{key} 需要有效的非空文字",
            )
            _require(
                key != "titles" or "labels" not in changes[index], "同一组的 titles 与 labels 冲突"
            )
            changes[index][key] = text.replace("\r\n", "\n").replace("\r", "\n")
    return [(i, changes[str(i)]) for i in order]


def _names(batch):
    # Reserve even absent previews. Otherwise a second document can silently supply
    # the first chart's missing PNG when both references have the same filename.
    families = {}
    for group, _ in batch:
        for ref in group.references:
            prefix = re.match(r"^[0-9]{11}_", ref)
            family = prefix[0] if prefix else ref
            families.setdefault((group.origin, family), {})[ref] = (
                ref[len(prefix[0]) :] if prefix else ref
            )

    def normalized(name):
        return unicodedata.normalize("NFC", name).casefold()

    used = set()
    names = {}
    serial = 0
    for (origin, _), family in families.items():
        # Keep a graph's VizML, data and preview on the same IBM numeric prefix.
        candidates = list(family)
        while any(normalized(name) in used for name in candidates):
            serial += 1
            candidates = [f"{serial:011d}_{suffix}" for suffix in family.values()]
        for ref, name in zip(family, candidates, strict=True):
            _check(normalized(name) not in used, f"成员名冲突 {name}")
            used.add(normalized(name))
            names[origin, ref] = name
    return names


def _elements(node):
    return [child for child in node.childNodes if child.nodeType == child.ELEMENT_NODE]


def _set_text(node, value, *, html=False):
    _check(not _elements(node), "不支持替换含子元素的文字")
    for child in list(node.childNodes):
        node.removeChild(child)
    if html:
        body = escape(value, quote=False).replace("\n", "<BR>")
        data = f'<head><style type="text/css"></style></head><BR>{body}'
        node.appendChild(node.ownerDocument.createCDATASection(data))
    else:
        node.appendChild(node.ownerDocument.createTextNode(value))


def _change(group_node, changes):
    if "titles" in changes or "labels" in changes:
        _set_text(_elements(group_node)[0], changes.get("titles", changes.get("labels")))
    for key, kind in [("titles", "title"), ("texts", "text")]:
        if key not in changes:
            continue
        nodes = [
            n
            for n in group_node.getElementsByTagNameNS("*", "text")
            if (n.getAttribute("type") or "text").lower() == kind
        ]
        if key == "titles" and not nodes and group_node.localName == "heading":
            continue  # Chart-only headings have an outline label but no title object.
        _require(len(nodes) == 1, f"{key} 需要组内恰有一个 {kind} 文字对象")
        children = _elements(nodes[0])
        _check(len(children) == 1 and children[0].localName == "html", "不支持此文字对象结构")
        _set_text(children[0], changes[key], html=True)


def _structure(raw, group, changes, mapping, ids):
    # Recheck the exact bytes before DOM parsing. Never enable DTDs on a second read.
    _XML().parse(group.source, raw)
    with minidom.parseString(raw) as doc:
        root = doc.documentElement
        nodes = [n for n in _elements(root) if n.localName in ("heading", "container")]
        _check(group.position < len(nodes), "源文件输出组已变化")
        current = nodes[group.position]
        for node in nodes:
            if node is not current:
                root.removeChild(node)
        refs = []
        for node in root.getElementsByTagName("*"):
            for attr in ("VDPId", "ViZmlSource", "tableId"):
                ident = node.getAttribute(attr)
                if ident not in ("", "0"):
                    _check(ident not in ids, f"原生对象 ID 冲突 {attr}={ident}")
                    ids.add(ident)
            for attr, value in node.attributes.items():
                if value and attr.lower().endswith(("uri", "path", "href")):
                    _check(node.localName == "object" and attr == "uri", f"不支持的引用属性 {attr}")
                    refs.append(value)
                    _check(value in mapping, f"未知对象引用 {value}")
                    if value != mapping[value]:
                        node.setAttribute(attr, mapping[value])
            if node.localName in _PATHS:
                value = "".join(
                    c.data for c in node.childNodes if c.nodeType in (c.TEXT_NODE, c.CDATA_SECTION_NODE)
                )
                refs.append(value)
                _check(value in mapping, f"未知成员引用 {value}")
                if value != mapping[value]:
                    _set_text(node, mapping[value])
            elif node.localName.lower().endswith(("path", "uri", "href")):
                _check(False, f"不支持的引用节点 {node.localName}")
        _check(Counter(refs) == Counter(group.references), "查看器成员引用与清单不一致")
        if changes:
            _change(current, changes)
        if len(nodes) == 1 and not changes and all(k == v for k, v in mapping.items()):
            return raw
        return doc.toxml(encoding="utf-8", standalone=False)


def _write(path, batch):
    _check(len(batch) < _MAX_MEMBERS, "输出组数量超限")
    names = _names(batch)
    copied = set()
    ids = set()
    table_ids = set()
    expected = []
    total = 0
    output = path.open("xb")
    try:
        with output, ZipFile(output, "w", ZIP_DEFLATED) as dest:
            for number, (group, changes) in enumerate(batch):
                mapping = {ref: names[group.origin, ref] for ref in group.references}
                suffix = "_heading.xml" if group.source.endswith("_heading.xml") else ".xml"
                source = f"outputViewer{number:010d}{suffix}"
                with ZipFile(group.path) as original:
                    members = set(original.namelist())
                    tables = {
                        item["references"]["dataPath"]
                        for item in group.items
                        if item["format"].startswith("light")
                    }
                    for ref, name in mapping.items():
                        if name in copied or ref not in members:
                            continue
                        info = original.getinfo(ref)
                        total += info.file_size
                        _check(len(copied) + len(batch) + 2 <= _MAX_MEMBERS, "合并后成员数量超限")
                        _check(
                            info.file_size <= _MAX_MEMBER and total <= _MAX_TOTAL, "合并后成员大小超限"
                        )
                        data = original.read(ref)
                        if ref in tables:
                            # tableId is optional in the XML. The light header always carries it.
                            ident = int.from_bytes(data[31:39], "little", signed=True)
                            _check(ident not in table_ids, f"原生表格 ID 冲突 {ident}")
                            table_ids.add(ident)
                        dest.writestr(name, data, compress_type=info.compress_type)
                        copied.add(name)
                    structure = original.getinfo(group.source)
                    _check(structure.file_size <= _MAX_XML, "查看器 XML 超限")
                    xml = _structure(original.read(group.source), group, changes, mapping, ids)
                    total += len(xml)
                    _check(len(xml) <= _MAX_XML and total <= _MAX_TOTAL, "合并后结构大小超限")
                    dest.writestr(source, xml, compress_type=structure.compress_type)
                for item in group.items:
                    refs = {k: mapping[v] for k, v in item["references"].items()}
                    expected.append(dict(item, index=len(expected) + 1, references=refs, source=source))
                    if item["depth"] == 1:
                        expected[-1]["label"] = changes.get(
                            "titles", changes.get("labels", item["label"])
                        )
            dest.writestr(_MANIFEST, b"allowPivoting=true")
        result = inspect_spv(path)
        _check(result["items"][1:] == expected, "另存后输出项或引用与预期不符")
        return dict(
            path=str(path),
            counts=result["counts"],
            warnings=result["warnings"],
            renamed=[
                dict(source_index=i, old=old, new=new) for (i, old), new in names.items() if old != new
            ],
        )
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def edit(sources: list[Path], out: Path, params: dict) -> dict:
    """Merge by default. Apply select, delete, order, then edits keyed by original group.

    titles changes a heading's label and its existing title text, labels only the
    outline label. texts replaces a single ordinary text object with plain text.
    split=True creates a new directory containing one SPV per retained group.
    """
    _require(isinstance(sources, list) and sources, "需要至少一个 SPV 输入文件")
    out = Path(out)
    groups = []
    for index, path in enumerate(sources):
        loaded, _, unused = _load(Path(path), index)
        _check(not unused, f"存在归属不明确的成员 {unused[:3]}")
        groups.extend(loaded)
    plan = _plan(params, len(groups))
    split = params.get("split", False)
    _require(split or out.suffix.lower() == ".spv", "输出文件扩展名应为 .spv")
    batch = [(groups[i], changes) for i, changes in plan]
    outputs = []
    if split:
        out.mkdir(parents=True, exist_ok=False)
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
    try:
        if split:
            for number, entry in enumerate(batch):
                outputs.append(_write(out / f"{number:04d}.spv", [entry]))
        else:
            outputs.append(_write(out, batch))
    except BaseException as exc:
        if split:
            for item in outputs:
                Path(item["path"]).unlink(missing_ok=True)
            out.rmdir()
        if isinstance(exc, (BadZipFile, KeyError, EOFError)):
            raise AppError(5, "编辑时源文件已变化或损坏") from exc
        raise
    return dict(
        path=str(out),
        split=split,
        groups=[i for i, _ in plan],
        outputs=outputs,
        structure_verified=True,
        validated=False,
    )
