import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from spssq import native_check
from spssq.errors import AppError
from spssq.spv_write import write_spv


class NativeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "original.spv"
        self.out = self.source.with_name("verify")
        write_spv(
            dict(title="示例", tables=[dict(title="结果", rows=["r"], columns=["c"], values=[[2]])]),
            self.source,
        )
        self.run_gui = Mock(s={})
        self.run_gui.ibm.side_effect = self.reply
        self.color = 12

    def reply(self, action, **kw):
        path = Path(kw["file"])
        self.assertNotEqual(path, self.source)
        self.assertEqual(path.parent, self.out.resolve())
        obj = dict(kind="pivot", index=3, background=self.color)
        result = dict(items=[dict(kind="pivot", index=3, cells=[["2"]])], objects=[obj])
        if kw.get("edit_copy"):
            target = path.with_name("edited_" + path.name)
            shutil.copyfile(path, target)
            result["saved"] = str(target)
            obj.update(before=11, background=12)
        return result

    def test_copy_only_and_reopen(self):
        original = self.source.read_bytes()
        result = native_check.verify(self.run_gui, self.source, self.out, True)
        self.assertTrue(result["edited_and_reopened"])
        self.assertFalse(result["validated"])
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(self.run_gui.ibm.call_count, 2)

    def test_format_must_persist(self):
        self.color = 11
        with self.assertRaisesRegex(AppError, "未保留"):
            native_check.verify(self.run_gui, self.source, self.out, True)

    def test_dirty_document_blocks_before_opening(self):
        self.run_gui.s["edit_state"] = "dirty"
        with self.assertRaises(AppError):
            native_check.verify(self.run_gui, self.source, self.out, False)
        self.run_gui.ibm.assert_not_called()
        self.assertFalse(self.out.exists())
