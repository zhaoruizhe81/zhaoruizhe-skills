import json
import sys
import unittest
from enum import Enum
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from spssq import ibm_worker
from spssq.documents import handle


def collection(values):
    return SimpleNamespace(Size=values.__len__, GetItemAt=values.__getitem__)


def native():
    obj = Mock()
    obj.IsEqualTo.side_effect = lambda other: other is obj
    return obj


def prop(obj, getter, setter, initial):
    read = getattr(obj, getter)
    read.return_value = initial
    getattr(obj, setter).side_effect = lambda *args: setattr(read, "return_value", args[-1])


def item(kind, label):
    obj = native()
    obj.GetType.return_value = kind
    prop(obj, "GetDescription", "SetDescription", label)
    obj.GetTreeLevel.return_value = 1
    obj.GetSubType.return_value = obj.GetProcedureName.return_value = ""
    obj.IsSelected.return_value = obj.IsCurrentItem.return_value = False
    prop(obj, "IsVisible", "SetVisible", True)
    prop(obj, "GetPageBreak", "SetPageBreak", False)
    prop(obj, "GetAlignment", "SetAlignment", 0)
    return obj


def matrix(rows, cols):
    obj = native()
    obj.GetNumRows.return_value, obj.GetNumColumns.return_value = rows, cols
    prop(obj, "GetValueAt", "SetValueAt", "1.20")
    prop(obj, "GetTextColorAt", "SetTextColorAt", 0)
    prop(obj, "GetTextStyleAt", "SetTextStyleAt", 0)
    prop(obj, "GetNumericFormatAt", "SetNumericFormatAt", "#.#")
    obj.GetUnformattedValueAt.return_value = "1.20001"
    return obj


class DocumentTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.req = dict(
            path=str(self.root / "input.sav"),
            dataset="工作",
            rows=2,
            columns=3,
            output="Spssq_test",
            clean=True,
        )
        c = self.client = Mock()
        c.OutputItemType = SimpleNamespace(ROOT=6, HEAD=2, PIVOT=5, CHART=1, TEXT=7)
        c.OutputItemAlignment = SimpleNamespace(Left=0, Center=1, Right=2)
        c.SpssTextStyleTypes = SimpleNamespace(
            SpssTSRegular=0, SpssTSBold=1, SpssTSItalic=2, SpssTSBoldItalic=3
        )
        c.SpssWindowStates = SimpleNamespace(SpssNormal=0, SpssMaximized=1, SpssMinimized=2)
        c.ChartExportFormat.png = "png"
        c.DocExportFormat.SpssFormatPdf = "pdf"
        data = self.data = c.GetActiveDataDoc.return_value
        data.GetDocumentPath.return_value = self.req["path"]
        data.GetDatasetName.return_value = self.req["dataset"]
        data.GetCaseCount.return_value = 2
        data.GetVariableCount.return_value = 3
        data.IsModified.return_value = False
        self.doc, self.other = native(), native()
        self.doc.IsDesignatedOutputDoc.return_value = True
        self.other.IsDesignatedOutputDoc.return_value = False
        self.other.GetOutputUI().GetTitleText.return_value = "[Other]"
        self.ui = self.doc.GetOutputUI()
        self.ui.GetTitleText.return_value = "*输出 [Spssq_test] - 查看器"
        self.ui.GetVisible.return_value = True
        c.GetOutputDocuments.return_value = collection([self.other, self.doc])
        self.items = [item(6, "输出"), item(2, "频率"), item(5, "组别"), item(1, "图表")]
        self.doc.GetOutputItems.return_value = collection(self.items)
        for obj in self.items[:2]:
            head = obj.GetSpecificType()
            prop(head, "IsExpanded", "SetExpanded", True)
            head.GetChildCount.return_value = 0
        self.table = self.items[2].GetSpecificType()
        self.table.DataCellArray.return_value = self.cells = matrix(2, 3)
        self.table.RowLabelArray.return_value = matrix(2, 1)
        self.table.ColumnLabelArray.return_value = matrix(1, 3)
        prop(self.table, "GetTitleText", "SetTitleText", "组别")
        prop(self.table, "GetCaptionText", "SetCaptionText", "")
        self.chart = self.items[3]
        self.chart.GetSpecificType().SPSSSubtype.return_value = "CHART"
        self.chart.IsEditable.return_value = True
        prop(self.chart, "GetWidth", "SetWidth", 200)
        self.chart.GetHeight.return_value = 100
        self.chart.GetXML.return_value = '<visualization id="a"/>'
        self.chart.GetSpecificType().SetXML.side_effect = lambda x: setattr(
            self.chart.GetXML, "return_value", x
        )
        self.docs = []
        c.GetSyntaxDocuments.return_value = collection(self.docs)
        c.NewSyntaxDoc.side_effect = self.new_doc
        c.OpenSyntaxDoc.side_effect = self.new_doc

    def new_doc(self, path=""):
        for old in self.docs:
            old.IsDesignatedSyntaxDoc.return_value = False
        doc = native()
        doc.GetDocumentPath.return_value = path
        doc.IsModified.return_value = False
        doc.IsDesignatedSyntaxDoc.return_value = True
        prop(doc, "GetSyntax", "SetSyntax", Path(path).read_text(encoding="utf-8-sig") if path else "")
        ui = doc.GetSyntaxUI()
        ui.GetTitleText.return_value = f"语法 {len(self.docs)}"
        prop(ui, "GetVisible", "SetVisible", False)
        prop(ui, "GetWindowState", "SetWindowState", 0)
        doc.CloseDocument.side_effect = lambda: self.docs.remove(doc)
        self.docs.append(doc)
        return doc

    def call(self, family, op, **params):
        self.last = dict(self.req, family=family, op=op, params=params)
        result = handle(self.client, self.last)
        json.dumps(result, allow_nan=False)
        return result

    def test_viewer_outline_and_edits(self):
        self.assertEqual(
            [x["kind"] for x in self.call("viewer", "list")["items"]],
            ["root", "head", "pivot", "chart"],
        )
        for index in (0, 1):
            self.assertFalse(self.call("viewer", "collapse", index=index)["value"])
            self.assertFalse(self.call("viewer", "collapse", index=index)["changed"])
            self.assertTrue(self.call("viewer", "expand", index=index)["value"])
            self.assertTrue(self.call("viewer", "inspect", index=index)["expanded"])
        self.call("viewer", "rename", index=2, value="新名称")
        self.assertEqual(self.items[2].GetDescription(), "新名称")
        self.assertEqual(self.table.GetTitleText(), "组别")
        self.assertFalse(self.call("viewer", "hide", index=2)["value"])
        self.assertTrue(self.call("viewer", "show", index=2)["value"])
        self.assertTrue(self.call("viewer", "page-break", index=2, value=True)["value"])
        self.other.GetOutputItems.assert_not_called()

    def test_insert_uses_relative_position(self):
        children = [item(7, "原文")]
        head = self.items[1].GetSpecificType()
        head.GetChildCount.side_effect = children.__len__
        head.GetChildItem.side_effect = children.__getitem__
        head.InsertChildItem.side_effect = lambda child, pos: children.insert(pos, child)
        self.doc.CreateTextItem.return_value = item(7, "新文")
        self.call("viewer", "insert", index=1, kind="text", text="新文", position=0)
        self.assertEqual([c.GetDescription() for c in children], ["新文", "原文"])
        with self.assertRaises(ValueError):
            self.call("viewer", "insert", index=1, kind="text", text="新文", position=3)
        self.doc.CreateTextItem.assert_called_once_with("新文")

    def test_wrong_type_or_invalid_params_never_dispatch(self):
        for family, op, params in [
            ("pivot", "get", dict(index=3, row=0, column=0)),
            ("viewer", "expand", dict(index=2)),
            ("viewer", "hide", dict(index=True)),
            ("viewer", "rename", dict(index=-1, value="x")),
            ("viewer", "show", dict(index=1)),
            ("viewer", "hide", dict(index=2, extra=True)),
            ("chart", "width", dict(index=3, value=0)),
            ("syntax", "set", dict(token=None, value="x")),
            ("syntax", "run", {}),
        ]:
            with self.subTest(params=params), self.assertRaises(ValueError):
                self.call(family, op, **params)
            self.assertNotIn("_dispatched", self.last)
        self.client.RunSyntax.assert_not_called()

    def test_recheck_data_viewer_and_item_before_dispatch(self):
        obj = self.items[2]
        for change in (
            lambda: setattr(self.data.IsModified, "return_value", True),
            lambda: setattr(self.ui.GetVisible, "return_value", False),
            lambda: setattr(self.other.IsDesignatedOutputDoc, "return_value", True),
            lambda: self.items.__setitem__(2, item(5, "组别")),
        ):
            self.data.IsModified.return_value = False
            self.ui.GetVisible.return_value = True
            self.other.IsDesignatedOutputDoc.return_value = False
            obj.GetDescription.side_effect = change
            with self.assertRaises(RuntimeError):
                self.call("viewer", "rename", index=2, value="新名称")
            obj.SetDescription.assert_not_called()
            self.assertNotIn("_dispatched", self.last)

    def test_failed_readback_is_not_success(self):
        self.cells.SetValueAt.side_effect = None
        with self.assertRaisesRegex(RuntimeError, "回读"):
            self.call("pivot", "set", index=2, row=1, column=2, value="替换值")
        self.assertTrue(self.last["_dispatched"])
        self.cells.SetValueAt.assert_called_once_with(1, 2, "替换值")

    def test_cells_labels_and_native_formats(self):
        coords = dict(index=2, row=1, column=0)
        self.assertEqual(
            self.call("pivot", "inspect", index=2)["areas"]["data"], dict(rows=2, columns=3)
        )
        self.assertEqual(self.call("pivot", "get", **coords, field="raw")["value"], "1.20001")
        self.call("pivot", "set", **coords, area="row_labels", value="乙")
        self.table.RowLabelArray().SetValueAt.assert_called_once_with(1, 0, "乙")
        self.cells.SetValueAt.assert_not_called()
        self.call("pivot", "format", **coords, field="color", value="#ff0080")
        self.cells.SetTextColorAt.assert_called_once_with(1, 0, 0x8000FF)
        self.assertEqual(self.call("pivot", "get", **coords, field="color")["value"], "#FF0080")
        self.call("pivot", "format", **coords, field="style", value="bold_italic")
        self.cells.SetTextStyleAt.assert_called_once_with(1, 0, 3)
        self.call("pivot", "format", **coords, field="numeric_format", value="##.#%")
        self.cells.SetNumericFormatAt.assert_called_once_with(1, 0, "##.#%")

    def test_cell_bounds_values_and_format_validation(self):
        for invalid in [
            dict(row=True),
            dict(column=-1),
            dict(row=2),
            dict(value=9),
            dict(area="other"),
            dict(area="column_labels", row=1),
            dict(field="margin_left", value=37),
            dict(field="numeric_format", area="row_labels"),
            dict(field="raw"),
            dict(field="value"),
            dict(field="style", value="dim"),
            dict(field="hidden", value=1),
        ]:
            params = dict(index=2, row=0, column=0, value="x")
            params.update(invalid)
            with self.subTest(params=params), self.assertRaises(ValueError):
                self.call("pivot", "format" if "field" in params else "set", **params)
            self.assertNotIn("_dispatched", self.last)

    def test_decimals_verify_display_not_alignment(self):
        coords = dict(index=2, row=0, column=1, field="decimals")
        self.assertEqual(self.call("pivot", "get", **coords)["value"], 2)
        self.cells.SetNumericFormatAtWithDecimal.side_effect = lambda *args: setattr(
            self.cells.GetValueAt, "return_value", "1.200"
        )
        self.call("pivot", "format", **coords, value=3)
        self.cells.SetNumericFormatAtWithDecimal.assert_called_once_with(0, 1, "#.#", 3)
        self.cells.SetHDecDigitsAt.assert_not_called()
        self.cells.GetValueAt.return_value = "缺失"
        with self.assertRaises(RuntimeError):
            self.call("pivot", "format", **coords, value=1)
        self.assertNotIn("_dispatched", self.last)

    def test_transpose_and_autofit(self):
        def transpose():
            self.table.DataCellArray.return_value = matrix(3, 2)

        self.table.PivotManager().TransposeRowsWithColumns.side_effect = transpose
        self.assertTrue(self.call("pivot", "transpose", index=2)["verified"])
        self.table.GetWidth.return_value = 500
        self.assertFalse(self.call("pivot", "autofit", index=2)["verified"])
        self.assertEqual(self.call("pivot", "title", index=2, value="标题")["value"], "标题")

    def test_chart_insert_under_header(self):
        image = self.root / "图.png"
        image.write_bytes(b"mock")
        parent = self.items[0].GetSpecificType()
        parent.GetChildCount.side_effect = [0, 0, 1]
        parent.GetChildItem.return_value = self.chart
        self.doc.CreateImageChartItem.return_value = self.chart
        result = self.call("chart", "insert", index=0, file=str(image), label="图表")
        self.assertEqual(result["kind"], "chart")
        self.doc.CreateImageChartItem.assert_called_once_with(str(image), "图表")
        parent.InsertChildItem.assert_called_once_with(self.chart, 0)
        with self.assertRaises(ValueError):
            self.call("chart", "insert", index=3, file=str(image), label="图表")

    def test_worker_chart_inspect_serializes_opaque_spss_type(self):
        class OutputItemType:
            pass

        code = OutputItemType()
        self.client.OutputItemType.CHART = code
        self.chart.GetType.return_value = code
        self.chart.GetSpecificType().SPSSSubtype.return_value = code
        self.items.extend([None] * 8 + [self.chart])
        request = dict(self.req, action="document", family="chart", op="inspect", params={"index": 12})
        src, dst = self.root / "request.json", self.root / "response.json"
        src.write_text(json.dumps(request), encoding="utf-8")
        with patch.dict(sys.modules, SpssClient=self.client):
            ibm_worker.main(src, dst)
        response = json.loads(dst.read_text(encoding="utf-8"))
        self.assertTrue(response["ok"], response)
        self.assertEqual(response["data"]["index"], 12)
        self.assertEqual(response["data"]["chart_type"], "CHART")
        self.client.StopClient.assert_called_once_with()

    def test_chart_inspect_and_xml_with_native_output_item_type(self):
        class OutputItemType(Enum):
            CHART = 1
            GRAPHBOARD = 2
            IMAGE = 3

        self.client.OutputItemType = OutputItemType
        self.chart.GetType.return_value = OutputItemType.CHART
        self.chart.GetSubType.return_value = OutputItemType.CHART
        subtype = self.chart.GetSpecificType().SPSSSubtype
        for native in OutputItemType:
            subtype.return_value = native
            result = self.call("chart", "inspect", index=3)
            self.assertEqual(result["kind"], "chart")
            self.assertEqual(result["chart_type"], native.name)
            if native is OutputItemType.IMAGE:
                with self.assertRaises(ValueError):
                    self.call("chart", "xml", index=3)
            else:
                self.assertIn("token", self.call("chart", "xml", index=3))
        subtype.return_value = object()
        self.assertEqual(self.call("chart", "inspect", index=3)["chart_type"], "UNKNOWN")

    def test_other_native_enums_return_json_labels(self):
        a = self.client.OutputItemAlignment = Enum("Alignment", "Left Center Right")
        self.chart.GetAlignment.return_value = a.Left
        self.assertEqual(self.call("chart", "align", index=3, value="right")["value"], "right")
        s = self.client.SpssTextStyleTypes = Enum(
            "Style", "SpssTSRegular SpssTSBold SpssTSItalic SpssTSBoldItalic"
        )
        self.cells.GetTextStyleAt.return_value = s.SpssTSRegular
        result = self.call("pivot", "format", index=2, row=0, column=0, field="style", value="bold")
        self.assertEqual((result["before"], result["value"]), ("regular", "bold"))
        w = self.client.SpssWindowStates = Enum("State", "SpssNormal SpssMaximized SpssMinimized")
        prop(self.ui, "GetWindowState", "SetWindowState", w.SpssNormal)
        self.assertEqual(self.call("viewer", "state", value="maximized")["value"], "maximized")

    def test_chart_xml_and_size(self):
        self.assertEqual(self.call("chart", "inspect", index=3)["chart_type"], "CHART")
        self.call("chart", "align", index=3, value="center")
        self.chart.SetAlignment.assert_called_once_with(1)
        self.assertEqual(self.call("chart", "width", index=3, value=420)["value"], 420)
        token = self.call("chart", "xml", index=3)["token"]
        for value in ("<bad>", "<bad/>", "<!DOCTYPE a><visualization/>"):
            with self.assertRaises(ValueError):
                self.call("chart", "set-xml", index=3, token=token, value=value)
        xml = '<visualization id="b"/>'
        result = self.call("chart", "set-xml", index=3, token=token, value=xml)
        self.assertNotEqual(token, result["token"])
        with self.assertRaises(RuntimeError):
            self.call("chart", "set-xml", index=3, token=token, value=xml)
        self.chart.GetSpecificType().SetXML.assert_called_once_with(xml)

    def test_export_private_staging_no_replace_even_with_race(self):
        target = self.root / "图.png"

        def race(name, fmt):
            self.assertNotEqual(str(target), name)
            self.assertEqual(fmt, "png")
            target.write_bytes(b"old")
            Path(name).write_bytes(b"new")

        self.chart.ExportToImage.side_effect = race
        for _ in range(2):
            with self.assertRaises(FileExistsError):
                self.call("chart", "export", index=3, file=str(target))
            self.assertEqual(target.read_bytes(), b"old")
        self.chart.ExportToImage.assert_called_once()
        self.assertEqual(list(self.root.iterdir()), [target])
        pdf = self.root / "表.pdf"
        self.items[2].ExportToDocument.side_effect = lambda name, fmt: Path(name).write_bytes(b"pdf")
        self.assertEqual(self.call("pivot", "export", index=2, file=str(pdf))["bytes"], 3)
        self.assertEqual(pdf.read_bytes(), b"pdf")

    def test_export_paths_and_missing_output(self):
        for name in ("relative.png", str(self.root / "a.sps"), str(self.root / "a:b.png")):
            with self.assertRaises(ValueError):
                self.call("chart", "export", index=3, file=name)
        self.chart.ExportToImage.assert_not_called()
        with self.assertRaisesRegex(RuntimeError, "非空"):
            self.call("chart", "export", index=3, file=str(self.root / "x.png"))
        self.assertFalse(list(self.root.iterdir()))

    def test_syntax_edit_save_copy_and_do_not_execute(self):
        token = self.call("syntax", "new")["token"]
        self.assertEqual(self.call("syntax", "list")["items"][0]["token"], token)
        new_token = self.call("syntax", "set", token=token, value="* 说明.\n")["token"]
        with self.assertRaises(RuntimeError):
            self.call("syntax", "append", token=token, value="旧令牌")
        token = self.call("syntax", "append", token=new_token, value="DISPLAY DICTIONARY.")["token"]
        text = self.call("syntax", "get", token=token)["value"]
        self.assertEqual(text, "* 说明.\nDISPLAY DICTIONARY.")
        path = self.root / "语法.sps"
        self.assertTrue(self.call("syntax", "save", token=token, file=str(path))["copy"])
        self.assertEqual(path.read_bytes(), text.encode("utf-8-sig"))
        with self.assertRaises(FileExistsError):
            self.call("syntax", "save", token=token, file=str(path))
        self.docs[0].SaveAs.assert_not_called()
        self.docs[0].RunSyntax.assert_not_called()
        self.client.RunSyntax.assert_not_called()

    def test_syntax_replace_uses_half_open_character_offsets(self):
        token = self.call("syntax", "new")["token"]
        token = self.call("syntax", "set", token=token, value="* 中文.")["token"]
        with self.assertRaises(ValueError):
            self.call("syntax", "replace", token=token, start=3, end=1, value="错误")
        token = self.call("syntax", "replace", token=token, start=2, end=4, value="替换")["token"]
        self.assertEqual(self.call("syntax", "get", token=token)["value"], "* 替换.")
        self.docs[0].RunSyntax.assert_not_called()

    def test_syntax_open_unique_state_and_safe_close(self):
        path = self.root / "语法.sps"
        path.write_text("* 测试.", encoding="utf-8-sig")
        token = self.call("syntax", "open", file=str(path))["token"]
        with self.assertRaises(ValueError):
            self.call("syntax", "open", file=str(path))
        self.client.OpenSyntaxDoc.assert_called_once_with(str(path))
        self.call("syntax", "state", token=token, value="maximized")
        doc = self.docs[0]
        doc.GetSyntaxUI().SetWindowState.assert_called_once_with(1)
        doc.IsModified.return_value = True
        dirty = self.call("syntax", "list")["items"][0]["token"]
        with self.assertRaisesRegex(RuntimeError, "未保存"):
            self.call("syntax", "close", token=dirty)
        doc.CloseDocument.assert_not_called()
        doc.IsModified.return_value = False
        self.assertTrue(self.call("syntax", "close", token=token)["closed"])

    def test_syntax_never_edits_replacement_or_reused_doc(self):
        token = self.call("syntax", "new")["token"]
        old = self.docs[0]
        self.client.NewSyntaxDoc.side_effect = lambda: old
        with self.assertRaisesRegex(RuntimeError, "独立"):
            self.call("syntax", "new")
        other = self.new_doc()
        other.GetSyntaxUI().GetVisible.return_value = True
        with self.assertRaises(RuntimeError):
            self.call("syntax", "set", token=token, value="x")
        other.GetSyntaxUI().GetTitleText.return_value = old.GetSyntaxUI().GetTitleText()
        with self.assertRaisesRegex(RuntimeError, "不唯一"):
            self.call("syntax", "set", token=token, value="x")
        old.SetSyntax.assert_not_called()
        other.SetSyntax.assert_not_called()
