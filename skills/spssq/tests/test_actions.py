import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from spssq import cli, targets
from spssq.errors import AppError
from spssq.spv_write import write_spv
from spssq.workflow import Run, choose, digest, write


def row(hwnd, owner=0, pid=7, kind="dialog"):
    return dict(
        hwnd=hwnd,
        owner=owner,
        pid=pid,
        exe="stats.exe",
        kind=kind,
        title="频率" if owner else "工作副本",
    )


class TargetTests(unittest.TestCase):
    def setUp(self):
        self.rows = [row(1, kind="editor"), row(2, 1), row(3, 2), row(4, pid=8, kind="editor")]

    def test_select_and_filter_instances(self):
        self.assertEqual([g["pid"] for g in targets.instances(self.rows)], [7, 8])
        self.assertEqual(choose(self.rows, None, pid=8)["hwnd"], 4)
        with self.assertRaises(AppError):
            choose(self.rows, 4, pid=7)
        with patch("spssq.cli.windows", return_value=self.rows):
            self.assertEqual(
                cli.execute(cli.parser().parse_args(["windows", "--pid", "7", "--owner", "2"])),
                [self.rows[2]],
            )
        with self.assertRaises(AppError):
            cli.execute(cli.parser().parse_args(["focus", "--hwnd", "4"]))

    def test_owner_chain_never_crosses_instances_or_loops(self):
        self.assertEqual(targets.chain(self.rows, self.rows[2]), [2, 1])
        for bad in [row(3, 4), row(3, 3), row(3, 9)]:
            with self.assertRaises(AppError):
                targets.chain(self.rows, bad)

    def test_probe_unambiguous_live_editor_only(self):
        from contextlib import nullcontext

        a, b = self.rows[0], dict(self.rows[3], title="另一个数据集")
        args = cli.parser().parse_args(["probe", "--pid", "7", "--hwnd", "1"])
        with (
            patch("spssq.cli.exclusive", nullcontext),
            patch("spssq.cli.windows") as snapshots,
            patch("spssq.cli.call") as call,
        ):
            call.return_value = dict(title=a["title"], visible=True)
            snapshots.return_value = [a, b]
            self.assertTrue(cli.execute(args)["matched"])
            call.assert_called_once_with(a["exe"], "identify")
            dirty = dict(a, title="*" + a["title"])
            snapshots.return_value = [dirty, b]
            self.assertFalse(cli.execute(args)["matched"])
            call.return_value["modified"] = True
            self.assertTrue(cli.execute(args)["matched"])
            snapshots.return_value = [dirty, dict(b, title=a["title"])]
            self.assertIsNone(cli.execute(args)["connected"])
            snapshots.return_value = [a, b]
            args.pid, args.hwnd = 8, 4
            info = cli.execute(args)
            self.assertFalse(info["matched"])
            self.assertEqual(info["connected"], a)
            snapshots.return_value = [a, self.rows[3]]
            self.assertIsNone(cli.execute(args)["connected"])
            snapshots.side_effect = [[a, b], [dict(a, hwnd=9), b]]
            self.assertIsNone(cli.execute(args)["connected"])

    def test_dismiss_requires_same_popup_and_safe_button(self):
        nodes = [
            dict(role="label", name="更改尚未保存"),
            dict(role="push button", path=[1], name="取消"),
            dict(role="button", name="关闭", visible=False),
        ]
        child = self.rows[2]
        with (
            patch("spssq.targets.windows", return_value=self.rows),
            patch("spssq.targets.desktop") as desk,
            patch("spssq.controls.act") as act,
        ):
            desk.return_value.tree.return_value = nodes
            info = targets.inspect_popup(child)
            self.assertEqual(info["category"], "unsaved")
            self.assertEqual(len(info["buttons"]), 1)
            with self.assertRaises(AppError):
                targets.dismiss(child, info["token"], "确定")
            nodes[0]["name"] = "覆盖现有文件"
            with self.assertRaises(AppError):
                targets.dismiss(child, info["token"], "取消")
            act.assert_not_called()
            act.side_effect = lambda *args: self.rows.remove(child)
            new = targets.inspect_popup(child)
            self.assertEqual(targets.dismiss(child, new["token"], "取消")["category"], "overwrite")
            act.assert_called_once_with(child, "click", [1], "取消", "push button")

    def test_classes(self):
        for text, kind in [
            ("授权许可", "license"),
            ("会话恢复", "recovery"),
            ("Send report", "crash_report"),
            ("警告", "warning"),
            ("ERROR", "error"),
            ("Confirm", "confirmation"),
            ("其他", "unknown"),
            ("频率", "procedure"),
        ]:
            self.assertEqual(targets.classification(text, [], False), kind)
        self.assertEqual(targets.classification("统计", [], True), "subdialog")


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        source = root / "sample.sav"
        source.write_bytes(b"sample")
        r = self.r = Run.create(root, source)
        Path(r.s["work"]).write_bytes(source.read_bytes())
        self.editor = row(1, kind="editor")
        r.s.update(
            sha256=digest(source),
            editor=self.editor,
            document={"dataset": "d"},
            status_labels=[],
            baseline=[],
            submission="submission_unknown",
            metadata={},
        )
        self.items = [{"index": 0, "kind": "root"}, {"index": 1, "kind": "pivot"}]
        r.items = Mock(return_value=self.items)
        r.ibm = Mock()
        r.parse = Mock(return_value={"group": {"valid": 5}})
        win = patch("spssq.workflow.windows", return_value=[self.editor])
        self.windows = win.start()
        self.addCleanup(win.stop)

    def test_resume_unknown_after_failure_only_once(self):
        r = self.r
        r.record("submitting")
        r.record("failed")
        r.items.return_value = []
        with self.assertRaisesRegex(AppError, "尚无"):
            r.reconcile("submission")
        r.items.return_value = self.items
        r.parse.side_effect = AppError(5, "摘要缺失")
        with self.assertRaises(AppError):
            r.reconcile("submission")
        self.assertEqual(r.s["submission"], "submission_unknown")
        r.parse.side_effect = None
        r.reconcile("submission")
        self.assertEqual(Run.load(r.root).s["submission"], "submitted")
        self.assertEqual(json.loads((r.root / "results.json").read_text())["q1"]["group"]["valid"], 5)
        for op in [lambda: r.reconcile("submission"), r.submit]:
            with self.assertRaises(AppError):
                op()
        r.ibm.assert_not_called()

    def test_reconcile_dialog_drops_stale_selection(self):
        r = self.r
        r.s.update(submission="pending", dialog=row(2, 1), selection={"variables": ["group"]})
        r.reconcile("dialog")
        self.assertNotIn("selection", r.s)
        self.assertNotIn("dialog", r.s)
        self.windows.return_value.append(row(3, 1))
        with patch("spssq.workflow.desktop") as desk:
            desk.return_value.dialog_state.return_value = {"variables": []}
            self.assertEqual(r.reconcile("dialog")["dialog"]["hwnd"], 3)
        r.ibm.assert_not_called()

    def test_prepare_finds_existing_empty_viewer(self):
        r = self.r
        r.s.pop("baseline")
        r.s.update(submission="pending")
        r.record("preparing")
        r.record("failed")
        self.windows.return_value.append(dict(row(5, kind="viewer"), title=f"[{r.s['output']}]"))
        r.items.return_value = self.items[:1]
        r.reconcile("prepare")
        r.ibm.assert_not_called()
        with self.assertRaises(AppError):
            r.reconcile("prepare")
        r.s.pop("editor")
        with self.assertRaises(AppError):
            r.reconcile("prepare")

    def test_recover_save_only_verifies_existing_copy(self):
        r = self.r
        r.s.update(
            submission="submitted", artifacts={"results": "results.json"}, delivery={"save": "writing"}
        )
        write(r.root / "items.json", self.items)
        target = r.root / (r.s["output"] + ".spv")
        write_spv(
            json.loads((Path(__file__).resolve().parents[1] / "examples/table.json").read_bytes()),
            target,
        )
        original = target.read_bytes()
        r.ibm.return_value = {"items": self.items}
        self.assertEqual(r.reconcile("save"), str(target))
        self.assertEqual([c.args[0] for c in r.ibm.call_args_list], ["verify"])
        with self.assertRaises(AppError):
            r.reconcile("save")
        self.assertEqual(target.read_bytes(), original)

    def test_checkpoint_without_desktop(self):
        self.r.record("prepared")
        self.r.s.update(pending_edit=dict(op="cell-set", row=3))
        self.r.record("edit_unknown")
        self.r.record("failed")
        result = cli.execute(cli.parser().parse_args(["checkpoint", "--run-dir", str(self.r.root)]))
        self.assertEqual(result["last_confirmed"]["action"], "prepared")
        self.assertEqual(result["pending_edit"]["row"], 3)
