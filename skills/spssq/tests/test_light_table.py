import json
import sys
import unittest
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from spssq.errors import AppError
from spssq.light_table import read_table
from spssq.spv import inspect_spv
from spssq.spv_write import _appearance, _formats, write_spv

MEMBER = "00000000001_lightTableData.bin"


def _text(text):
    raw = text.encode("utf-8")
    return pack("<I", len(raw)) + raw


def _label(text):
    return b"\x06" + _text(text) + b"X" + _text("") + _text(text)


def _template(pattern, *args):
    modifier = b"1" + pack("<III", 0, 0, 6) + bytes(4) + b"XX"
    raw = b"\0" + modifier + _text(pattern) + pack("<I", len(args))
    for arg in args:
        if isinstance(arg, list):
            raw += pack("<I", len(arg)) + b"".join(bytes(4) + value for value in arg)
        else:
            raw += bytes(4) + arg
    return raw


def _leaf(label, index):
    return label + pack("<3xIII", 2, index, 0)


def _group(merge, *children):
    return _label("有效") + pack("<BxBIII", merge, 1, 2, 0xFFFFFFFF, len(children)) + b"".join(children)


def _dimension(name, axis, *categories):
    return (
        _label(name)
        + pack("<BBIBBBiI", 0, axis, 2, 1, 0, 1, -1, len(categories))
        + b"".join(categories)
    )


def _cell(index, number):
    return pack("<QBBId", index, 1, 0x58, 0x052802, number)


def _oms_cells(node, row=(), column=(), axis=None):
    if node.tag == "dimension":
        axis = node.get("axis")
    elif node.tag == "category":
        if axis == "row":
            row += (node.get("text"),)
        else:
            column += (node.get("text"),)
    elif node.tag == "cell":
        yield (row, column), node
    for child in node:
        yield from _oms_cells(child, row, column, axis)


class LightTableTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "读表.spv"
        # Only appearance and formats are shared with the writer. Build axes and cells independently.
        self.prefix = (
            pack("<HI33x", 1, 3)
            + _label("标题")
            + _label("Frequencies")
            + b"1"
            + _label("表名")
            + b"XX"
            + bytes(4)
            + _appearance()
            + _formats()
        )
        self.dims = (
            pack("<I", 2)
            + _dimension("行", 0, _leaf(_label("a"), 0), _leaf(_label("b"), 1))
            + _dimension("列", 1, _leaf(_label("x"), 0))
        )
        self.axes = pack("<5I", 0, 1, 1, 0, 1)

    def archive(self, data, *, extra=None):
        with ZipFile(self.path, "w") as archive:
            archive.writestr(MEMBER, data)
            archive.writestr("META-INF/MANIFEST.MF", "allowPivoting=true")
            archive.writestr(
                "outputViewer0000000000_heading.xml",
                (
                    "<heading><label/><container><label>其他标题</label><table><tableStructure>"
                    f"<dataPath>{MEMBER}</dataPath></tableStructure></table></container></heading>"
                ),
            )
            if extra:
                archive.writestr(extra, data)

    def reject(self, member=MEMBER):
        with self.assertRaises(AppError) as caught:
            read_table(self.path, member)
        self.assertEqual(caught.exception.code, 5)

    def test_round_trip_select_by_member(self):
        table = dict(
            title="甲 <&> 乙",
            rows=["甲", "乙"],
            columns=["N", "均值", "差值"],
            values=[[0, 1.125, -0.001], [2, 3, 4.55]],
            decimals=[0, 1, 2],
        )
        write_spv(dict(title="输出", tables=[dict(table, values=[[0] * 3] * 2), table]), self.path)
        member = "00000000002_lightTableData.bin"
        result = read_table(self.path, member)
        self.assertEqual(result["member"], member)
        self.assertEqual((result["version"], result["cells"]), (3, 6))
        for key in ("title", "rows", "columns", "values"):
            self.assertEqual(result[key], table[key])
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_nested_groups_reordered_leaves_sparse_cells_and_missing(self):
        category = pack("<BBId", 2, 0x58, 0x052800, 2) + _text("var") + _text("乙") + b"\0"
        group = _group(0, _group(1, _leaf(category, 1), _leaf(_label("甲"), 0)))
        dims = (
            pack("<I", 2)
            + _dimension("分组", 0, group)
            + _dimension("统计", 1, _leaf(_label("频率"), 0), _leaf(_label("百分比"), 1))
        )
        cells = pack("<I", 3) + _cell(2, 4) + _cell(0, 1) + _cell(3, -sys.float_info.max)
        self.archive(self.prefix + dims + self.axes + cells + b"\x01")
        result = read_table(self.path, MEMBER)
        self.assertEqual(result["title"], "表名")
        self.assertEqual(result["rows"], ["乙", "甲"])
        self.assertEqual(result["columns"], ["频率", "百分比"])
        self.assertEqual(result["dimensions"][0]["codes"], [dict(variable="var", value=2), None])
        self.assertEqual(result["dimensions"][0]["groups"], [dict(label="有效", start=0, stop=2)])
        self.assertEqual(result["values"], [[4, None], [1, None]])
        self.assertEqual(result["numeric_formats"], [["F40.2", "F40.2"], ["F40.2", None]])
        self.assertEqual(result["cells"], 3)

    def test_codes_keep_types_variable_and_leaf_order_independent_of_display(self):
        number = b"\x02X" + pack("<Id", 0x052800, -0.125) + _text("v") + _text("001") + b"\x02"
        string = b"\x04X" + pack("<I", 0x010500) + _text("甲") + _text("s") + b"\x02" + _text("001")
        rows = _dimension("组", 0, _leaf(number, 2), _leaf(string, 0), _leaf(_label("001"), 1))
        dims = pack("<I", 2) + rows + _dimension("统计", 1, _leaf(_label("频率"), 0))
        self.archive(self.prefix + dims + self.axes + pack("<I", 2) + _cell(0, 3) + _cell(2, 2))
        table = read_table(self.path, MEMBER)
        self.assertEqual(table["rows"], ["001", "甲", "001"])
        self.assertEqual(table["values"], [[2], [3], [None]])
        self.assertEqual(
            table["dimensions"][0]["codes"],
            [dict(variable="v", value=-0.125), dict(variable="s", value="001"), None],
        )
        self.assertEqual(json.loads(json.dumps(table, allow_nan=False)), table)

    def test_numeric_cell_uses_raw_value_with_label_and_modifier(self):
        modifier = b"1" + pack("<II", 0, 1) + _text("a") + pack("<II", 6, 0) + b"XX"
        value = b"\0\x02" + modifier + pack("<Id", 0x052800, 1.25) + _text("x") + _text("甲") + b"\x02"
        self.archive(self.prefix + self.dims + self.axes + pack("<IQ", 1, 1) + value)
        self.assertEqual(read_table(self.path, MEMBER)["values"], [[None], [1.25]])

    def test_localized_literal_and_fixed_strings(self):
        # SPSS 27 writes a literal single space this way in the Comments cell of Notes.
        space = bytes.fromhex("03 01000000 20 58 00000000 01000000 20 00")
        local = b"\x03" + _text("<无>") + b"X" + _text("notes") + _text("<none>") + b"\x01"
        for raw, expected in ((space, " "), (local, "<无>"), (_label("123"), "123")):
            with self.subTest(expected=expected):
                cells = pack("<IQ", 1, 0) + raw
                self.archive(self.prefix + self.dims + self.axes + cells)
                result = read_table(self.path, MEMBER)
                self.assertEqual(result["values"], [[expected], [None]])
                self.assertEqual(result["numeric_formats"], [[None], [None]])
                self.assertEqual(result["cells"], 1)

    def test_raw_string_and_numeric_formats_follow_axes(self):
        string = (
            b"\x04X" + pack("<I", 0x010500) + _text("一") + _text("code") + b"\x02" + _text(" 001 ")
        )
        percent = b"\x02X" + pack("<Id", 0x1F0902, 0.125) + _text("pct") + _text("比例") + b"\x03"
        cells = pack("<IQ", 2, 1) + percent + pack("<Q", 0) + string
        self.archive(self.prefix + self.dims + pack("<5I", 0, 1, 1, 1, 0) + cells)
        result = read_table(self.path, MEMBER)
        self.assertEqual(result["values"], [[" 001 ", 0.125]])
        self.assertEqual(result["numeric_formats"], [[None, "PCT9.2"]])

    def test_variable_name_and_other_numeric_format(self):
        name = b"\x05X" + _text("group") + _text("分组") + b"\x02"
        duration = pack("<QBBId", 1, 1, 0x58, 0x190D02, 3.25)
        self.archive(self.prefix + self.dims + self.axes + pack("<IQ", 2, 0) + name + duration)
        result = read_table(self.path, MEMBER)
        self.assertEqual(result["values"], [["group"], [3.25]])
        self.assertEqual(result["numeric_formats"], [[None], [None]])

    def test_templates_in_title_footnotes_and_cells(self):
        # The display mode is defined after titles and notes. Inserted text is literal.
        variable = b"\x05X" + _text("group") + _text("组别^1") + b"\x00"
        pair = _template("[%1: * ^1:]1", [variable, _label("id")])
        title = _template("^1 交叉表", pair)
        note = b"\0X" + _text(r"Dependent Variable\: ^1") + pack("<II", 1, 0) + _label("id")
        notes = pack("<I", 2) + note + b"X" + pack("<i", 1) + _label("隐藏") + b"X" + pack("<i", -1)
        prefix = self.prefix.replace(_label("表名") + b"XX" + bytes(4), title + b"XX" + notes)
        cell = _template("[%1:, ^1:]1", [variable, _label(" 另一个 ")])
        self.archive(prefix + self.dims + self.axes + pack("<IQ", 1, 1) + cell)
        result = read_table(self.path, MEMBER)
        self.assertEqual(result["title"], "组别^1 * id 交叉表")
        self.assertEqual(result["footnotes"], ["Dependent Variable: id"])
        self.assertEqual(result["values"], [[None], ["组别^1,  另一个 "]])

    def test_bad_templates(self):
        deep = _label("a")
        for _ in range(17):
            deep = _template("^1", deep)
        prefix = self.prefix + self.dims + self.axes + pack("<IQ", 1, 0)
        for reason, raw in {
            "missing": _template("^2", _label("a")),
            "list as scalar": _template("^1", [_label("a"), _label("b")]),
            "bad marker": _template("[%1:, ^1:]1", [_label("a")]).replace(
                bytes(4) + _label("a"), pack("<I", 1) + _label("a")
            ),
            "unsupported": _template("[%1:^2:]1", _label("a")),
            "truncated": _template("^1", _label("a"))[:-1],
            "depth": deep,
            "expansion": _template("^1" * 1025, _label("a" * 4096)),
        }.items():
            with self.subTest(reason=reason):
                self.archive(prefix + raw)
                self.reject()

    def test_composite_axes_with_permuted_leaves(self):
        dims = (
            pack("<I", 3)
            + _dimension("组", 0, _leaf(_label("乙"), 1), _leaf(_label("甲"), 0))
            + _dimension("列", 1, _leaf(_label("x"), 0))
            + _dimension("统计", 0, _leaf(_label("N"), 0), _leaf(_label("均值"), 1))
        )
        cells = pack("<I", 3) + _cell(1, 8) + _cell(2, 4) + _cell(0, 3)
        paths = [["乙", "N"], ["乙", "均值"], ["甲", "N"], ["甲", "均值"]]
        self.archive(self.prefix + dims + pack("<6I", 0, 2, 1, 2, 0, 1) + cells)
        table = read_table(self.path, MEMBER)
        self.assertEqual(table["rows"], ["N", "均值"] * 2)
        self.assertEqual(table["row_paths"], paths)
        self.assertEqual(table["values"], [[4], [None], [3], [8]])
        self.archive(self.prefix + dims + pack("<6I", 0, 1, 2, 1, 2, 0) + cells)
        table = read_table(self.path, MEMBER)
        self.assertEqual(table["column_paths"], paths)
        self.assertEqual(table["values"], [[4, None, 3, 8]])
        for invalid in ((0, 1, 1, 0, 1, 2), (0, 1, 2, 1, 0, 1), (1, 1, 1, 0, 1, 2)):
            self.archive(self.prefix + dims + pack("<6I", *invalid) + cells)
            self.reject()

    def test_ibm_regression_and_crosstabs_when_available(self):
        from spssq.oxml import _read

        base = Path(__file__).resolve().parents[1] / "runs/stat05"
        for name, count in (("reg-zh", 4), ("reg-en", 4), ("crosstabs", 2), ("cross-en", 2)):
            with self.subTest(name=name):
                path = base / name / "output.spv"
                if not path.exists():
                    self.skipTest(f"缺少 {name} 实机样本")
                tables = _read(path.with_suffix(".xml")).iter("pivotTable")
                expected = [t for t in tables if t.get("subType") != "Notes"]
                pivots = [t for t in inspect_spv(path)["items"] if t["kind"] == "pivot"]
                self.assertEqual(len(pivots), count)
                for item, node in zip(pivots, expected, strict=True):
                    table = read_table(path, item["references"]["dataPath"])
                    self.assertEqual(table["title"], node.get("text"))
                    self.assertEqual(table["subtype"], node.get("subType"))
                    self.assertEqual(
                        table.get("footnotes", []), [n.get("text") for n in node.iter("note")]
                    )
                    self.check_oms_cells(table, node)

    def check_oms_cells(self, table, node):
        cells = dict(_oms_cells(node))
        self.assertEqual(table["cells"], len(cells))
        rows = table.get("row_paths", [[label] for label in table["rows"]])
        cols = table.get("column_paths", [[label] for label in table["columns"]])
        for r, row in enumerate(rows):
            for c, col in enumerate(cols):
                value = table["values"][r][c]
                cell = cells.pop((tuple(row), tuple(col)), None)
                if cell is None or cell.get("null") == "true":
                    self.assertIsNone(value)
                elif "number" in cell.attrib:
                    self.assertAlmostEqual(value, float(cell.get("number")), places=10)
                    fmt = {"pct": "PCT", "g": "G", None: "F"}[cell.get("format")]
                    self.assertEqual(
                        table["numeric_formats"][r][c], f"{fmt}40.{cell.get('decimals', '0')}"
                    )
                else:
                    self.assertEqual(value, cell.get("text"))
        self.assertFalse(cells)

    def test_group_depth_limit(self):
        tree = _leaf(_label("a"), 0)
        for _ in range(33):
            tree = _group(1, tree)
        dims = pack("<I", 2) + _dimension("A", 0, tree) + _dimension("B", 1, _leaf(_label("b"), 0))
        self.archive(self.prefix + dims + self.axes + bytes(4))
        self.reject()

    def test_axis_permutation_and_singleton_layer(self):
        cells = pack("<I", 2) + _cell(1, 8) + _cell(0, 3)
        self.archive(self.prefix + self.dims + pack("<5I", 0, 1, 1, 1, 0) + cells)
        result = read_table(self.path, MEMBER)
        self.assertEqual(result["values"], [[3, 8]])
        self.assertEqual(result["columns"], ["a", "b"])
        self.archive(self.prefix + self.dims + pack("<5I", 1, 1, 0, 1, 0) + cells)
        result = read_table(self.path, MEMBER)
        self.assertEqual(result["values"], [[3], [8]])
        self.assertEqual(result["columns"], [None])
        self.assertEqual(result["dimensions"][1]["axis"], "layer")

    def test_single_axis_and_singleton_layer_above_matrix(self):
        cells = pack("<I", 2) + _cell(0, 3) + _cell(1, 8)
        a = _dimension("A", 0, _leaf(_label("a"), 0), _leaf(_label("b"), 1))
        for counts, values in [((0, 1, 0), [[3], [8]]), ((0, 0, 1), [[3, 8]])]:
            self.archive(self.prefix + pack("<I", 1) + a + pack("<4I", *counts, 0) + cells)
            table = read_table(self.path, MEMBER)
            self.assertEqual(table["values"], values)
            self.assertEqual(table["columns" if counts[1] else "rows"], [None])
        dims = a + _dimension("B", 1, _leaf(_label("c"), 0)) + _dimension("C", 2, _leaf(_label("d"), 0))
        self.archive(self.prefix + pack("<I", 3) + dims + pack("<6I", 1, 1, 1, 2, 0, 1) + cells)
        self.assertEqual(read_table(self.path, MEMBER)["values"], [[3], [8]])

    def test_archive_and_member_checks(self):
        data = self.prefix + self.dims + self.axes + pack("<I", 0)
        other = "orphan_lightTableData.bin"
        self.archive(data, extra=other)
        for name in (other, "missing_lightTableData.bin", "META-INF/MANIFEST.MF", "../" + MEMBER):
            self.reject(name)
        self.archive(data, extra="../unsafe")
        self.reject()

    def test_malformed_or_unsupported(self):
        prefix = self.prefix + self.dims + self.axes
        one = prefix + pack("<I", 1)
        data = one + _cell(0, 5)
        for reason, bad in {
            "v1": data[:2] + pack("<I", 1) + data[6:],
            "oversized string": data[:40] + b"\xff" * 4 + data[44:],
            "unsupported label": data[:39] + b"\x07" + data[40:],
            "unsupported cell": one + bytes(8) + b"\x07",
            "bad fixed flag": one + bytes(8) + b"\x03" + _label("1")[1:] + b"\x02",
            "bad UTF-8": one + bytes(8) + _label("x").replace(b"x", b"\xff"),
            "truncated text": one + bytes(8) + _label("中文")[:-1],
            "non-finite": one + _cell(1, float("nan")),
            "duplicate cell": prefix + pack("<I", 2) + _cell(0, -sys.float_info.max) + _cell(0, 3),
            "cell index": one + _cell(2, 1),
            "cell count": prefix + b"\xff" * 4,
            "truncated": data[:-1],
            "trailing": data + b"\x01\x01",
            "axes": self.prefix + self.dims + pack("<6I", 0, 1, 1, 0, 0, 0),
            "multiple layers": self.prefix + self.dims + pack("<6I", 1, 1, 0, 0, 1, 0),
            "duplicate leaf": self.prefix
            + self.dims.replace(_leaf(_label("b"), 1), _leaf(_label("b"), 0))
            + self.axes
            + bytes(4),
        }.items():
            with self.subTest(reason=reason):
                self.archive(bad)
                self.reject()

    def test_sparse_matrix_limit(self):
        leaves = [_leaf(_label("a"), i) for i in range(1001)]
        dims = pack("<I", 2) + _dimension("A", 0, *leaves) + _dimension("B", 1, *leaves)
        self.archive(self.prefix + dims + self.axes + bytes(4))
        self.reject()
