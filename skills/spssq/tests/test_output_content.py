"""Exercise IBM readback through the actual snapshot and capture paths offline."""

import hashlib
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from spssq import evidence, ibm_worker, journal, results
from spssq.errors import AppError
from tests import test_documents, test_evidence, test_results


class OutputContentTests(unittest.TestCase):
    def setUp(self):
        self.docs = test_documents.DocumentTests()
        self.addCleanup(self.docs.doCleanups)
        self.docs.setUp()
        self.client = self.docs.client
        self.types = self.client.OutputItemType
        self.types.TITLE, self.types.PAGETITLE = 8, 9
        self.types.NOTE, self.types.WARNING = 10, 11
        self.items = self.docs.items

    def text_item(self, kind, text):
        item = test_documents.item(kind, "标题" if kind == self.types.TITLE else "页标题")
        test_documents.prop(item.GetSpecificType(), "GetTextContents", "SetTextContents", text)
        return item

    def read(self):
        return ibm_worker.handle(self.client, dict(self.docs.req, action="list"))["items"]

    def test_title_and_page_title_body_are_distinct_from_outline_labels(self):
        for kind in (self.types.TITLE, self.types.PAGETITLE):
            with self.subTest(kind=kind):
                self.items[3] = self.text_item(kind, "Q7 频率分析")
                before = self.read()[3]
                self.docs.call("viewer", "text", index=3, value="Q8 相关分析")
                after = self.read()[3]
                self.assertEqual(before["label"], after["label"])
                self.assertEqual(before["title_text"], "Q7 频率分析")
                self.assertEqual(after["title_text"], "Q8 相关分析")
                self.assertNotEqual(journal.checksum(before), journal.checksum(after))
                self.items[3].GetSpecificType().GetTextContents.return_value = None
                with self.assertRaisesRegex(RuntimeError, "正文"):
                    self.read()

    def bound_viewer(self):
        fixture = test_evidence.EvidenceTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        run = fixture.bound_run()
        self.docs.req.update(run.s["document"], output=run.s["output"])
        self.docs.data.GetDocumentPath.return_value = run.s["work"]
        self.docs.data.GetDatasetName.return_value = "数据集1"
        self.docs.data.GetCaseCount.return_value = 6
        self.docs.data.GetVariableCount.return_value = 2
        self.docs.ui.GetTitleText.return_value = fixture.viewer["title"]
        fixture.bridge.side_effect = lambda exe, action, **kw: ibm_worker.handle(
            self.client, dict(kw, action=action)
        )
        self.items.append(self.text_item(self.types.TITLE, "Q7 频率分析"))
        self.items.append(self.text_item(self.types.PAGETITLE, "Q7 页标题"))
        return fixture, run

    def test_changed_title_invalidates_snapshot_before_save(self):
        fixture, run = self.bound_viewer()
        run.s["baseline"] = self.read()[:1]
        run.snapshot()
        self.docs.call("viewer", "text", index=4, value="其他题目的分析")
        with self.assertRaisesRegex(AppError, "快照与当前查看器不一致"):
            run.archive("save")
        self.assertEqual([c.args[1] for c in fixture.bridge.call_args_list], ["list", "list"])
        self.docs.doc.SaveAs.assert_not_called()

    def test_pivot_visibility_and_caption_match_readback(self):
        fixture, _ = self.bound_viewer()
        target = self.items[2]
        target.IsCurrentItem.side_effect = lambda: target.SetCurrentItem.called
        target.IsSelected.side_effect = lambda: target.SetSelected.called
        self.docs.call("pivot", "caption", index=2, value="仅统计有效样本")
        fixture.capture(index=2)
        record = evidence.verify(fixture.out)
        content = record["item"]["content"]
        self.assertIs(content["visible"], True)
        self.assertEqual(content["caption"], "仅统计有效样本")
        self.assertEqual(record["binding"]["item_sha256"], journal.checksum(self.read()[2]))
        target.SetCurrentItem.assert_called_once_with()

    def test_capturing_otherwise_stable_viewer_detects_real_worker_changes(self):
        fixture, _ = self.bound_viewer()
        fixture.capture()
        manifest = (fixture.out / "evidence.json").read_text(encoding="utf-8")
        self.assertNotIn("Q7 频率分析", manifest)
        self.assertNotIn("Q7 页标题", manifest)
        self.assertEqual(evidence.verify(fixture.out)["unread_items"], [])
        changes = (
            ("viewer", "text", dict(index=4, value="Q8 相关分析")),
            ("viewer", "text", dict(index=5, value="Q8 页标题")),
            ("viewer", "hide", dict(index=2)),
            ("viewer", "page-break", dict(index=2, value=True)),
            ("pivot", "caption", dict(index=2, value="改变表注")),
        )
        for i, (family, op, params) in enumerate(changes):

            def change(family=family, op=op, params=params, **kw):
                self.docs.call(family, op, **params)
                return test_evidence.picture()

            fixture.grab.side_effect = change
            out = fixture.root / str(i)
            with (
                self.subTest(op=op, params=params),
                self.assertRaisesRegex(AppError, "输出内容发生变化"),
            ):
                fixture.capture(out=out)
            self.assertEqual(list(out.iterdir()), [])

    def test_chart_xml_is_hashed_and_unsupported_images_are_identified(self):
        chart = self.docs.chart
        xml = '<visualization id="private-data"/>'
        chart.GetXML.return_value = xml
        before = self.read()[3]
        self.assertEqual(before["xml_sha256"], hashlib.sha256(xml.encode()).hexdigest())
        self.assertNotIn("private-data", json.dumps(before))
        chart.GetXML.return_value = '<visualization id="revised"/>'
        self.assertNotEqual(before["xml_sha256"], self.read()[3]["xml_sha256"])
        chart.GetSpecificType().SPSSSubtype.return_value = "IMAGE"
        chart.GetXML.reset_mock()
        self.assertFalse(evidence._readable(self.read()[3]))
        chart.GetXML.assert_not_called()

    def test_native_types_remain_readable_and_json_serializable(self):
        self.types.CHART = object()
        chart = self.docs.chart
        chart.GetType.return_value = self.types.CHART
        chart.GetSubType.return_value = self.types.CHART
        chart.GetSpecificType().SPSSSubtype.return_value = SimpleNamespace(name="GRAPHBOARD")
        self.items.append(self.text_item(SimpleNamespace(name="TITLE"), "原生标题"))
        before = results.snapshot(self.read())["items"]
        self.assertEqual(before[3]["kind"], "chart")
        self.assertEqual(before[3]["subtype"], "CHART")
        self.assertEqual(before[3]["chart_type"], "GRAPHBOARD")
        self.assertTrue(evidence._readable(before[3]))
        self.assertEqual(before[4]["title_text"], "原生标题")
        self.assertEqual(before, self.read())

    def test_standard_frequencies_title_and_note_still_parse(self):
        title = self.text_item(self.types.TITLE, "频率")
        note = test_documents.item(self.types.NOTE, "备注")
        note.GetSpecificType.return_value = SimpleNamespace(GetTextContents=lambda: "过程备注")
        self.items[2:] = [title, note]
        items = self.read()
        self.assertEqual(items[3]["note_text"], "过程备注")
        parsed = results.parse(
            items + test_results.SPSS27[4:],
            test_results.EXPECTED,
            test_results.META,
            document={"dataset": "工作"},
        )
        self.assertEqual(parsed["group"]["valid"], 5)

    def test_notes_and_warnings_read_matrix_labels_and_caption(self):
        for kind in (self.types.NOTE, self.types.WARNING):
            with self.subTest(kind=kind):
                item = self.items[2]
                item.GetType.return_value = kind
                before = self.read()[2]
                self.assertTrue(evidence._readable(before))
                self.assertEqual(before["row_labels"], [["1.20"], ["1.20"]])
                self.assertEqual(before["column_labels"], [["1.20"] * 3])
                self.assertIn("caption", before)

    def test_root_baseline_and_transient_selection_do_not_destabilize_snapshots(self):
        before = self.read()
        self.items[0].GetSpecificType().GetChildCount.return_value = 6
        self.items[0].GetSpecificType().IsExpanded.return_value = False
        self.items[2].IsCurrentItem.return_value = self.items[2].IsSelected.return_value = True
        self.assertEqual(before, self.read())
        self.assertIs(before[2]["visible"], True)
        self.assertIs(before[2]["page_break"], False)
        self.items[2].IsVisible = Mock(side_effect=RuntimeError("读取可见性失败"))
        with self.assertRaisesRegex(RuntimeError, "可见性"):
            self.read()
