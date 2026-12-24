"""离线运行 compose，保留真实的清单展开、暂存、发布和回滚。"""

import hashlib
import io
import json
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from test_circuit import PinTable
from proteus_compose import cli
from proteus_compose.readback import IncompleteReadback


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/e1_key/manifest.json"
DATA = b":0100000000FF\r\n"
EOF = b":00000001FF\r\n"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class PipelineTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        enter = stack.enter_context
        root = Path(enter(tempfile.TemporaryDirectory())).resolve()
        self.source = root / "source files/board config.json"
        self.fw = self.source.parent / "固件 目录/test image.hex"
        self.fw.parent.mkdir(parents=True)
        self.fw.write_bytes(DATA + EOF)
        self.manifest = read_json(EXAMPLE)
        self.manifest["mcu"]["firmware"] = self.fw.relative_to(self.source.parent).as_posix()
        self.source.write_text(json.dumps(self.manifest), encoding="utf-8")
        self.out = root / "output files/test board.pdsprj"
        self.receipt = self.out.with_suffix(".report.json")
        self.lock = self.out.parent / ".prq-publish.lock"

        self.environment = enter(patch("proteus_compose.pipeline.environment"))
        enter(patch("core.schematic.ProteusLibScanner", PinTable))
        self.route = enter(patch("core.schematic.Schematic.layout_and_route"))
        enter(patch("core.schematic.Schematic.render_preview", side_effect=lambda p: p.write_bytes(b"png")))
        builder = enter(patch("core.dsn_builder.DsnBuilder"))
        builder.return_value.build_pdsprj.side_effect = lambda sch, p: p.write_bytes(self.image)
        self.image = b"original"
        self.inspect = enter(patch("proteus_compose.readback.check_project", return_value={}))

    def compose(self, code=0, *flags):
        with redirect_stdout(io.StringIO()) as stdout:
            result = cli.main(["compose", str(self.source), "-o", str(self.out), *flags])
        report = json.loads(stdout.getvalue())
        self.assertEqual((result, report["exitCode"]), (code, code), report.get("error"))
        if code:
            self.assertEqual(report["published"], [])
            path = self.out.parent / ".prq" / report["runId"] / "compose.report.json"
            self.assertEqual(read_json(path), report)
        return report

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.out.parent.iterdir() if p.is_file()}

    def test_firmware_errors_precede_library_access(self):
        self.fw.unlink()
        for content, reason in ((None, "缺失"), (b"", "为空"), (b":0100000000FE\n" + EOF, "第 1 行"),
                                (DATA, "EOF"), (EOF, "数据"), (DATA + EOF + DATA, "第 3 行")):
            with self.subTest(content=content):
                if content is not None:
                    self.fw.write_bytes(content)
                report = self.compose(1)
                self.assertEqual(report["checks"]["firmware"]["status"], "fail")
                self.assertIn(reason, report["error"])
        self.environment.assert_not_called()
        self.assertEqual(self.snapshot(), {})

    def test_unencodable_firmware_name(self):
        self.fw.rename(self.source.parent / "固件.hex")
        self.manifest["mcu"]["firmware"] = "固件.hex"
        self.source.write_text(json.dumps(self.manifest), encoding="utf-8")
        self.assertIn("/mcu/firmware 文件名", self.compose(1)["error"])
        self.environment.assert_not_called()
        self.assertEqual(self.snapshot(), {})

    def test_missing_library_and_bad_manifest(self):
        self.environment.side_effect = OSError("missing SYSTEM.LIB")
        self.assertIn("SYSTEM.LIB", self.compose(2)["checks"]["library"]["reason"])
        self.source.write_text("{}", encoding="utf-8")
        self.assertEqual(self.compose(1)["checks"]["syntax"]["status"], "fail")
        self.environment.assert_called_once()

    def test_spaces_and_published_digests(self):
        report = self.compose()
        self.route.assert_called_once()
        self.assertEqual(read_json(self.receipt), report)
        model = read_json(self.out.with_suffix(".resolved.json"))
        self.assertEqual(model["components"]["U1"]["properties"]["PROGRAM"], self.fw.name)
        files = self.snapshot()
        self.assertCountEqual(report["published"], [str(self.out.parent / n) for n in files])
        del files[self.receipt.name]
        self.assertEqual(set(files), {self.out.name, self.fw.name,
                                     "test board.preview.png", "test board.resolved.json"})
        self.assertEqual(files[self.fw.name], DATA + EOF)
        self.assertEqual(report["artifacts"], {n: hashlib.sha256(b).hexdigest() for n, b in files.items()})
        self.assertEqual(report["inputs"]["firmware"], report["artifacts"][self.fw.name])
        self.assertEqual(report["published"][-1], str(self.receipt))

    def test_conflict_lock_and_explicit_replace(self):
        self.compose()
        before = self.snapshot()
        self.image = b"new"
        self.assertIn("已存在", self.compose(1)["error"])
        self.assertEqual(self.snapshot(), before)
        self.lock.mkdir()
        self.assertIn("忙", self.compose(1, "--replace")["error"])
        self.assertEqual(self.snapshot(), before)
        self.lock.rmdir()
        report = self.compose(0, "--replace")
        self.assertEqual(self.out.read_bytes(), self.image)
        self.assertEqual(read_json(self.receipt), report)
        self.assertFalse(self.lock.exists())

    def test_replace_preserves_manual_edit_and_compares_original(self):
        self.compose()
        self.out.write_bytes(b"manual")
        before = self.snapshot()
        self.inspect.side_effect = [{}, ValueError("R1.VALUE changed")]
        report = self.compose(0, "--replace")
        self.assertEqual(self.inspect.call_args.args[0], self.out)
        self.assertIn("R1.VALUE", report["previousDifference"])
        self.assertEqual(report["preserved"], [self.out.name])
        self.assertEqual(self.snapshot(), before)
        revision = self.out.parent / ("revision-" + report["runId"])
        self.assertCountEqual(report["published"], [str(revision / n) for n in before])
        self.assertEqual((revision / self.out.name).read_bytes(), self.image)
        self.assertEqual(read_json(revision / self.receipt.name), report)

    def test_interrupted_moves_restore_every_file(self):
        self.compose()
        before = self.snapshot()
        self.image = b"new"
        rename = Path.rename

        def interrupt(src, dst):
            if dst == self.receipt and src.parent.name == "stage":
                self.assertEqual(self.out.read_bytes(), self.image)
                raise OSError("receipt move interrupted")
            return rename(src, dst)

        with patch.object(Path, "rename", interrupt):
            report = self.compose(2, "--replace")
        self.assertEqual(report["error"], "receipt move interrupted")
        self.assertEqual(report["checks"]["publish"]["status"], "fail")
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.lock.exists())

    def test_failed_rebuild_never_publishes(self):
        self.compose()
        before = self.snapshot()
        self.image = b"new"
        for step, error, code in (("route", RuntimeError("blocked net"), 2),
                                  ("readback", ValueError("wrong pin"), 1),
                                  ("readback", IncompleteReadback("partial scan"), 3)):
            with self.subTest(error=error):
                self.route.side_effect = error if step == "route" else None
                self.inspect.side_effect = error if step == "readback" else None
                report = self.compose(code, "--replace")
                self.assertEqual(report["checks"][step]["reason"], str(error))
                self.assertEqual(report["checks"]["publish"]["status"], "untested")
                self.assertEqual(self.snapshot(), before)
