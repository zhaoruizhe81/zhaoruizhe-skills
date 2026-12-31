import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from spssq import cli, data


class StrictInputTests(unittest.TestCase):
    stats = ["stats", "pearson", "--sav", "not-opened.sav"]

    def parse(self, argv, *, valid=False):
        out, err = io.StringIO(), io.StringIO()
        with (
            patch.object(cli.journal, "perform", return_value={}) as dispatch,
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            code = cli.main([*argv, "--json"])
        if valid:
            self.assertEqual(code, 0, err.getvalue())
            return dispatch.call_args.args[0]
        dispatch.assert_not_called()
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(json.loads(err.getvalue())["code"], 2)

    def test_bad_cli_payloads_stop_before_dispatch(self):
        for raw in [
            r'{"x":"x","y":"y","y":"z"}',
            r'{"a":[{"x":1,"\u0078":2}]}',
            r'{"k":"\ud800"}',
            r'{"\udc00":1}',
            '{"a":NaN}',
            '{"a":Infinity}',
            '{"a":-Infinity}',
            '{"a":1e500}',
            '{"a":-1e-999}',
            "[]",
            "null",
            "{}{}",
        ]:
            with self.subTest(raw=raw):
                self.parse([*self.stats, "--params", raw])

    def test_file_and_inline_options_are_exclusive(self):
        with TemporaryDirectory() as folder:
            p = Path(folder) / "中文.json"
            p.write_text('{"x":"x","y":"y"}', encoding="utf-8-sig")
            cmd = [*self.stats, "--params-file", str(p)]
            self.assertEqual(self.parse(cmd, valid=True).params, {"x": "x", "y": "y"})
            self.parse([*cmd, "--params-file", str(p)])
            self.parse([*cmd, "--params", "{}"])
            self.parse([*self.stats, "--params", "{}", "--params", "{}"])
            for bad in [b'{"y":1,"y":2}', b"\xff", b'{"a":1e999}']:
                p.write_bytes(bad)
                self.parse(cmd)

    def test_explicit_missing_cell_preserved_and_duplicates_rejected(self):
        cmd = ["cell", "set", "group", "--row", "1", "--run-dir", "unused"]
        args = self.parse([*cmd, "--value", "null"], valid=True)
        self.assertIsNone(args.value)
        self.parse([*cmd, "--value", "null", "--value", "2"])
        self.parse([*cmd, "--value", "1e-999"])
        self.parse([*cmd, "--value", "2", "--text", "2"])
        self.assertEqual(self.parse([*cmd, "--text", "NaN"], valid=True).value, "NaN")

    def test_non_ascii_pairs_and_zero_exponents(self):
        self.assertEqual(data.strict_json(r'["\ud83d\ude00",0e-999,-0.000e999]'), ["\U0001f600", 0, 0])

    def test_bad_chart_spec_does_not_publish(self):
        with TemporaryDirectory() as folder:
            spec = Path(folder) / "chart.json"
            spec.write_text('{"title":"a","labels":["a"],"values":[1],"values":[2]}')
            output = spec.with_suffix(".spv")
            with patch.dict("os.environ", LOCALAPPDATA=folder), redirect_stderr(io.StringIO()):
                self.assertEqual(
                    cli.main(["spv", "chart", str(spec), "--out", str(output), "--json"]), 2
                )
            self.assertFalse(output.exists())
