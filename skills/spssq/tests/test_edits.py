import shutil
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from spssq import data, edit_worker, edits, ibm_worker, table_model
from spssq.errors import AppError, NotDispatched
from spssq.workflow import Run, digest


class Cases:
    def __init__(self):
        self.values = [1, 1, 2, 2, 2, None]
        self.writes = []

    def __len__(self):
        return len(self.values)

    def __getitem__(self, key):
        return [self.values[key[0]]]

    def __setitem__(self, key, value):
        self.writes.append((key, value))
        self.values[key[0]] = value


class Dataset:
    def __init__(self):
        self.name = "数据集1"
        self.cases = Cases()
        self.varlist = {
            "group": SimpleNamespace(
                name="group", index=1, type=0, format="F8", label="", measurementLevel="NOMINAL"
            )
        }

    def __len__(self):
        return 2


class GridVariable:
    def __init__(self, name, width):
        self.name, self.type = name, width
        self.label, self.measurementLevel, self.role = "", "NOMINAL", "Input"
        self.columnWidth, self.alignment = 8, int(not width)
        self.missingValues = (0, None, None, None)
        self.valueLabels = {}
        self.format = (1, width, 0) if width else (5, 8, 0)

    @property
    def valueLabels(self):
        return SimpleNamespace(data=self.labels)

    @valueLabels.setter
    def valueLabels(self, value):
        self.labels = value

    @valueLabels.deleter
    def valueLabels(self):
        self.labels.clear()

    @property
    def format(self):
        return self.fmt

    @format.setter
    def format(self, spec):
        code, width, decimals = spec
        prefix = next(k for k, n in table_model.FORMATS.items() if n == code)
        self.fmt = f"{prefix}{width}" + (f".{decimals}" if decimals else "")


class GridCases(list):
    def insert(self, case, index):
        super().insert(index, case)

    def __getitem__(self, key):
        if isinstance(key, tuple):
            return [self[key[0]][key[1]]]
        return super().__getitem__(key)

    def __setitem__(self, key, value):
        self[key[0]][key[1]] = value


class Grid:
    def __init__(self, name):
        self.name = name
        self.cases = GridCases([[i, x] for i, x in enumerate([1, 1, 2, 2, 2, None], 1)])
        self.variables = [GridVariable("id", 0), GridVariable("group", 0)]
        self.varlist = self

    def __len__(self):
        return len(self.variables)

    def __getitem__(self, key):
        if isinstance(key, str):
            key = next(i for i, v in enumerate(self.variables) if v.name == key)
        var = self.variables[key]
        var.index = key
        return var

    def insert(self, name, width, index):
        self.variables.insert(index, GridVariable(name, width))
        for row in self.cases:
            row.insert(index, "" if width else None)

    def __delitem__(self, index):
        del self.variables[index]
        for row in self.cases:
            del row[index]

    def signature(self):
        return repr(([edit_worker._dictionary(v) for v in self.variables], self.cases))


class EditTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.source = root / "练习 01.sav"
        shutil.copyfile(Path(__file__).resolve().parents[1] / "examples/data/练习 01.sav", self.source)
        self.run_job = Run.create(root, self.source)
        s = self.s = self.run_job.s
        self.work = Path(s["work"])
        shutil.copyfile(self.source, self.work)
        self.ds = Dataset()
        self.var = self.ds.varlist["group"]
        self.editor = dict(
            pid=42, hwnd=17, kind="editor", exe="stats.exe", title=f"{self.work.name} [{self.ds.name}]"
        )
        s.update(
            editor=self.editor.copy(),
            baseline=[],
            sha256=digest(self.source),
            document=dict(path=str(self.work), dataset=self.ds.name, columns=2, rows=6),
            metadata=dict(
                columns=2,
                rows=6,
                weight_index=0,
                variables=[dict(name=k, type="numeric", format="F8.0") for k in ("id", "group")],
            ),
        )
        self.run_job.record("prepared")
        self.client = Mock()
        self.doc = doc = self.client.GetActiveDataDoc.return_value
        doc.GetDocumentPath.return_value = str(self.work)
        doc.GetDatasetName.return_value = self.ds.name
        doc.GetVariableCount.return_value = 2
        doc.GetCaseCount.return_value = 6
        doc.IsActiveDataDoc.return_value = True
        doc.IsModified.return_value = False
        doc.IsEqualTo.side_effect = lambda other: other is doc
        self.viewer = viewer = Mock()
        viewer.GetOutputUI.return_value.GetTitleText.return_value = f"查看器 [{s['output']}]"
        viewer.IsDesignatedOutputDoc.return_value = True
        viewer.GetOutputItems.return_value.Size.return_value = 0
        viewer.IsEqualTo.side_effect = lambda other: other is viewer
        docs = self.client.GetOutputDocuments.return_value
        docs.Size.return_value = 1
        docs.GetItemAt.return_value = viewer
        self.api = api = Mock()
        api.ActiveDataset.return_value = self.ds.name
        api.GetVariableCount.return_value = 2
        api.GetCaseCount.return_value = 6
        api.GetVariableName.side_effect = ["id", "group"].__getitem__
        api.GetVariableType.side_effect = lambda i: self.var.type
        api.GetVariableFormat.side_effect = lambda i: self.var.format
        api.GetVariableLabel.side_effect = lambda i: self.var.label
        api.GetVariableMeasurementLevel.side_effect = lambda i: self.var.measurementLevel.lower()
        api.GetSplitVariableNames.return_value = []
        api.GetWeightVar.return_value = None
        api.Dataset.return_value = self.ds
        api.Cursor.side_effect = self.cursor
        api.EndDataStep.side_effect = self.modified
        self.client.RunSyntax.side_effect = self.program
        self.rows = [self.editor, dict(pid=77, kind="dialog")]
        patches = [
            patch("spssq.edits.windows", return_value=self.rows),
            patch("spssq.edits.call", side_effect=self.bridge),
        ]
        for p in patches:
            self.mock_call = p.start()
            self.addCleanup(p.stop)

    def bridge(self, exe, action, **kw):
        self.assertEqual((exe, action), ("stats.exe", "edit"))
        return ibm_worker.handle(self.client, dict(kw, action=action))

    def cursor(self, indexes, accessType):
        self.assertEqual((indexes, accessType), ([1], "r"))
        self.reader = Mock()
        self.reader.fetchmany.side_effect = [[(v,) for v in self.ds.cases.values], ()]
        return self.reader

    def modified(self):
        self.doc.IsModified.return_value = True
        self.editor["title"] = "*" + self.editor["title"].lstrip("*")

    def program(self, syntax):
        lines = syntax.splitlines()
        self.assertEqual((lines[0], lines[-1]), ("BEGIN PROGRAM PYTHON3.", "END PROGRAM."))
        self.assertTrue(all(len(line.encode()) <= 251 for line in lines))
        with patch.dict(sys.modules, spss=self.api):
            exec("\n".join(lines[1:-1]), {})

    def act(self, op, **kw):
        return edits.act(self.run_job, op, None if op == "save" else "GROUP", **kw)

    def grid(self):
        grid = Grid(self.ds.name)
        self.api.Dataset.return_value = grid
        self.api.IsActive.side_effect = lambda ds: ds is grid
        for api in (self.doc, self.api):
            api.GetVariableCount.side_effect = lambda: len(grid)
            api.GetCaseCount.side_effect = lambda: len(grid.cases)
        self.api.GetVariableName.side_effect = lambda i: grid[i].name
        self.api.GetVariableType.side_effect = lambda i: grid[i].type
        self.api.GetVariableFormat.side_effect = lambda i: grid[i].format

        def reader(indexes, accessType):
            self.assertEqual(accessType, "r")
            cursor = Mock()
            cursor.fetchmany.side_effect = [[(row[indexes[0]],) for row in grid.cases], ()]
            return cursor

        def begin():
            self.pre_step = grid.signature()

        def end():
            if self.pre_step != grid.signature():
                self.modified()

        self.api.Cursor.side_effect = reader
        self.api.StartDataStep.side_effect = begin
        self.api.EndDataStep.side_effect = end
        return grid

    def table(self, action, **params):
        return edits.table(self.run_job, action, params)

    @unittest.skipUnless(find_spec("pyreadstat") and find_spec("pandas"), "需要 SAV 测试依赖")
    def test_grid_edit_then_save_with_new_shape_and_renamed_column(self):
        import pandas as pd
        import pyreadstat

        grid = self.grid()
        read = self.table("read", row=5, column=1, rows=2, columns=2)
        self.assertEqual(read["value"], [[5, 2], [6, None]])
        self.assertFalse(self.table("write", row=1, column=1, values=[[1, 1]])["changed"])
        self.assertEqual(self.s["edit_state"], "clean")
        self.act("cell-set", row=1, value=8)
        self.table("insert-rows", row=1, values=[[0, 3], [4, 10]])
        self.table("delete-rows", row=2, count=1)
        self.act("cell-set", row=1, value=7)
        self.table("property", variable="group", field="name", value="组别")
        self.table(
            "insert-columns",
            column=2,
            variables=[dict(name="temp", type="string", width=6), dict(name="score", decimals=0)],
        )
        self.table("write", row=1, column=2, values=[["中", 4], ["乙", 10]])
        self.table("delete-columns", column=2, count=1)
        edits.act(self.run_job, "cell-set", "组别", row=7, value=42)
        self.assertEqual(
            self.table("read", row=1, column=1, rows=2, columns=3)["value"], [[0, 4, 7], [1, 10, 8]]
        )
        self.assertEqual(self.s["metadata"]["rows"], 6)
        self.assertEqual(self.s["document"]["rows"], 7)
        self.assertEqual(self.s["document"]["columns"], 3)

        def save(path):
            frame = pd.DataFrame(grid.cases, columns=[v.name for v in grid.variables])
            pyreadstat.write_sav(
                frame,
                path,
                variable_format={k: "F8.0" for k in frame},
                variable_measure={k: "nominal" for k in frame},
            )
            self.doc.GetDocumentPath.return_value = path
            self.doc.IsModified.return_value = False
            self.editor["title"] = f"{Path(path).name} [{grid.name}]"

        self.doc.SaveAs.side_effect = save
        self.assertEqual(self.act("save")["edit_state"], "saved")
        self.assertNotIn("live_metadata", self.s)
        self.assertEqual(self.s["metadata"]["variables"][2]["name"], "组别")
        self.assertEqual(self.table("read", row=7, column=3, rows=1, columns=1)["value"], [[42]])
        self.assertEqual(digest(self.work), digest(self.source))

    @unittest.skipUnless(find_spec("pyreadstat"), "需要 SAV 测试依赖")
    def test_grid_properties_and_type_round_trip(self):
        grid = self.grid()
        for field, value in [
            ("width", 12),
            ("decimals", 3),
            ("format", "COMMA10.2"),
            ("columns", 20),
            ("align", "center"),
            ("label", "分组"),
            ("measure", "ordinal"),
            ("role", "target"),
            ("values", [{"value": 1, "label": "甲"}, {"value": 2, "label": "乙"}]),
            ("missing", [{"lo": 7, "hi": 9}, {"lo": 99, "hi": 99}]),
            ("values", []),
            ("missing", []),
            ("type", "string"),
            ("width", 6),
            ("type", "numeric"),
        ]:
            with self.subTest(field=field, value=value):
                self.assertTrue(
                    self.table("property", variable="GROUP", field=field, value=value)["changed"]
                )
                self.assertEqual(self.table("property", variable="group", field=field)["value"], value)
        self.assertEqual([row[1] for row in grid.cases], [1, 1, 2, 2, 2, None])
        self.assertEqual(grid[1].role, "Target")
        self.assertEqual(grid[1].alignment, 2)
        self.assertEqual(grid[1].columnWidth, 20)

    @unittest.skipUnless(find_spec("pyreadstat"), "需要 SAV 测试依赖")
    def test_grid_preflight_and_stale_live_data(self):
        grid = self.grid()
        for action, params in [
            ("read", dict(row=True, column=1, rows=2, columns=2)),
            ("write", dict(row=1, column=1, values=[[1, 2], [2]])),
            ("write", dict(row=1, column=1, values=[[1, "not a number"]])),
            ("insert-rows", dict(row=8, count=1)),
            ("insert-columns", dict(column=1, variables=[{"name": "GROUP"}])),
            ("delete-columns", dict(column=1, count=2)),
            ("property", dict(variable="id", field="name", value="TO")),
            ("property", dict(variable="id", field="missing", value=[1, 1])),
            ("property", dict(variable="id", field="format", value="A10")),
            ("property", dict(variable="id", field="role", value="bad")),
        ]:
            with self.subTest(action=action, params=params), self.assertRaises(AppError):
                edits.table(self.run_job, action, params)
        self.mock_call.assert_not_called()
        grid.cases[4, 1] = 100
        with self.assertRaisesRegex(NotDispatched, "回读不一致"):
            self.table("write", row=1, column=1, values=[[11]])
        self.assertEqual(grid.cases[0][0], 1)
        self.assertEqual(self.s["edit_state"], "clean")
        self.assertNotIn("pending_edit", self.s)

    @unittest.skipUnless(find_spec("pyreadstat"), "需要 SAV 测试依赖")
    def test_clean_saved_read_and_noop_recovery_never_start_data_step(self):
        self.api.StartDataStep.side_effect = self.modified

        def timeout(exe, action, **kw):
            self.bridge(exe, action, **kw)
            raise AppError(4, "超时")

        for state in ("clean", "saved"):
            self.s["edit_state"] = state
            self.assertEqual(self.table("read", row=1, column=1, rows=1, columns=2)["value"], [[1, 1]])
            self.assertEqual(self.table("property", variable="id", field="role")["value"], "input")
            self.assertFalse(self.table("write", row=1, column=1, values=[[1]])["changed"])
            self.mock_call.side_effect = timeout
            with self.assertRaisesRegex(AppError, "超时"):
                self.table("property", variable="id", field="label", value="")
            self.mock_call.side_effect = self.bridge
            result = edits.reconcile(self.run_job)
            self.assertFalse(result["changed"])
            self.assertEqual(result["edit_state"], state)
            self.assertEqual(self.mock_call.call_args.kwargs["op"], "table-probe")
            self.assertFalse(self.doc.IsModified())
        self.api.StartDataStep.assert_not_called()
        self.client.RunSyntax.assert_not_called()
        self.doc.IsModified.return_value = True
        with self.assertRaisesRegex(RuntimeError, "已被编辑"):
            self.table("read", row=1, column=1, rows=1, columns=1)

    @unittest.skipUnless(find_spec("pyreadstat"), "需要 SAV 测试依赖")
    def test_structural_recovery_only_probes_new_shape(self):
        grid = self.grid()

        def timeout(exe, action, **kw):
            self.bridge(exe, action, **kw)
            raise AppError(4, "超时")

        self.mock_call.side_effect = timeout
        with self.assertRaisesRegex(AppError, "超时"):
            self.table("insert-rows", row=7, count=2)
        saved = Run.load(self.run_job.root)
        self.assertEqual(saved.s["document"]["rows"], 6)
        self.mock_call.side_effect = self.bridge
        result = edits.reconcile(saved)
        self.assertTrue(result["recovered"])
        self.assertEqual(self.mock_call.call_args.kwargs["op"], "table-probe")
        self.assertEqual(len(grid.cases), 8)
        self.assertEqual(saved.s["document"]["rows"], 8)
        self.assertEqual(len(saved.s["pending_edits"]), 1)

    def test_read_and_noop_do_not_mark_modified(self):
        self.assertIsNone(self.act("cell-get", row=6)["value"])
        self.reader.SetUserMissingInclude.assert_called_once_with(True)
        self.reader.close.assert_called_once_with()
        self.assertFalse(self.act("cell-set", row=1, value=1)["changed"])
        self.assertEqual(
            self.act("variable-get")["value"],
            dict(name="group", type="numeric", format="F8", label="", measure="nominal"),
        )
        self.assertFalse(self.act("variable-set", field="measure", value="NOMINAL")["changed"])
        self.api.StartDataStep.assert_not_called()
        self.doc.SetModified.assert_not_called()
        self.assertEqual(self.s["edit_state"], "clean")
        with self.assertRaises(AppError):
            self.act("save")

    def test_single_write_readback_repeated_write_and_missing(self):
        result = self.act("cell-set", row=1, value=7)
        self.assertEqual((result["before"], result["value"], result["edit_state"]), (1, 7, "dirty"))
        self.assertEqual(self.api.Cursor.call_count, 2)
        self.assertEqual(self.s["editor"], self.editor)
        self.assertFalse(self.act("cell-set", row=1, value=7)["changed"])
        self.act("cell-set", row=1, value=None)
        self.assertEqual(self.ds.cases.writes, [((0, 1), 7), ((0, 1), None)])
        self.assertEqual(len(self.s["pending_edits"]), 1)
        self.assertIsNone(self.s["pending_edits"][0]["value"])
        self.doc.SaveAs.assert_not_called()
        self.viewer.Delete.assert_not_called()

    def test_variable_edits_and_string_are_not_syntax(self):
        label = "甲'。END PROGRAM. 中文"
        self.assertEqual(self.act("variable-set", field="label", value=label)["value"], label)
        self.assertNotIn(label, self.client.RunSyntax.call_args.args[0])
        self.assertEqual(self.act("variable-get", field="label")["value"], label)
        self.act("variable-set", field="measure", value="ordinal")
        self.assertEqual(self.var.measurementLevel, "ORDINAL")
        self.var.type, self.var.format = 4, "A4"
        self.s["metadata"]["variables"][1].update(type="string", format="A4")
        self.ds.cases.values[0] = "x   "
        self.assertEqual(self.act("cell-set", row=1, value="中")["before"], "x")
        with self.assertRaises(AppError):
            self.act("cell-set", row=1, value="中文")

    def test_invalid_arguments_and_dialog_stop_before_dispatch(self):
        for row in (True, 0, -1, 7, 1.0):
            with self.assertRaises(AppError):
                self.act("cell-get", row=row)
        for value in (True, [], 2**55, float("nan"), float("inf"), "1"):
            with self.assertRaises(AppError):
                self.act("cell-set", row=1, value=value)
        for field, value in [("name", "x"), ("label", "\n"), ("measure", "unknown")]:
            with self.assertRaises(AppError):
                self.act("variable-set", field=field, value=value)
        self.rows.append(dict(pid=42, kind="dialog"))
        with self.assertRaisesRegex(AppError, "弹窗"):
            self.act("cell-set", row=1, value=2)
        self.mock_call.assert_not_called()

    def test_wrong_data_viewer_or_source_never_runs_program(self):
        self.viewer.IsDesignatedOutputDoc.return_value = False
        with self.assertRaisesRegex(RuntimeError, "指定"):
            self.act("cell-get", row=1)
        self.viewer.IsDesignatedOutputDoc.return_value = True
        self.doc.GetDocumentPath.return_value = str(self.source)
        with self.assertRaisesRegex(ValueError, "path"):
            self.act("cell-get", row=1)
        self.s["work"] = str(self.source)
        with self.assertRaises(AppError):
            self.act("cell-set", row=1, value=7)
        self.client.RunSyntax.assert_not_called()

    def test_filtered_cursor_and_write_readback_failure(self):
        self.ds.cases.values.pop()
        with self.assertRaisesRegex(RuntimeError, "筛选"):
            self.act("cell-get", row=1)
        self.reader.close.assert_called_once_with()
        self.ds.cases.values.append(None)
        self.api.EndDataStep.side_effect = lambda: self.ds.cases.values.__setitem__(0, 1)
        with self.assertRaisesRegex(RuntimeError, "回读"):
            self.act("cell-set", row=1, value=3)
        self.assertEqual(self.s["edit_state"], "edit_unknown")
        with self.assertRaisesRegex(AppError, "edit_unknown"):
            edits.reconcile(self.run_job)
        self.assertEqual(len(self.ds.cases.writes), 1)

    def test_timeout_after_commit_reconcile_reads_only(self):
        def timeout(exe, action, **kw):
            persisted = Run.load(self.run_job.root)
            self.assertEqual(persisted.s["pending_edit"]["value"], 8)
            self.bridge(exe, action, **kw)
            raise AppError(4, "超时")

        self.mock_call.side_effect = timeout
        with self.assertRaisesRegex(AppError, "超时"):
            self.act("cell-set", row=1, value=8)
        self.run_job = Run.load(self.run_job.root)
        self.mock_call.side_effect = self.bridge
        with self.assertRaisesRegex(AppError, "edit_unknown"):
            self.act("cell-set", row=1, value=8)
        self.assertEqual(self.act("cell-get", row=1)["edit_state"], "edit_unknown")
        result = edits.reconcile(self.run_job)
        self.assertEqual(
            (result["value"], result["edit_state"], result["recovered"]), (8, "dirty", True)
        )
        self.assertNotIn("pending_edit", self.run_job.s)
        self.api.StartDataStep.assert_called_once_with()

    def test_confirmed_preflight_failure_restores_previous_state(self):
        self.act("cell-set", row=1, value=8)
        self.mock_call.side_effect = NotDispatched(4, "查看器切换")
        with self.assertRaises(NotDispatched):
            self.act("cell-set", row=2, value=9)
        state = Run.load(self.run_job.root).s
        self.assertNotIn("pending_edit", state)
        self.assertEqual(state["edit_state"], "dirty")
        self.assertEqual([v["value"] for v in state["pending_edits"]], [8])

    def test_save_existing_or_outside_target_is_untouched(self):
        target = self.work.with_name("edited_" + "b" * 32 + ".sav")
        target.write_bytes(b"old")
        req = dict(path=str(self.work), file=str(target))
        with self.assertRaises(FileExistsError):
            edit_worker._save(self.doc, req, ibm_worker)
        self.assertEqual(target.read_bytes(), b"old")
        req["file"] = str(self.source)
        with self.assertRaises(ValueError):
            edit_worker._save(self.doc, req, ibm_worker)
        self.doc.SaveAs.assert_not_called()

    def test_output_switch_before_commit_stops_and_after_commit_is_unknown(self):
        self.viewer.IsEqualTo.return_value = False
        self.viewer.IsEqualTo.side_effect = None
        with self.assertRaisesRegex(RuntimeError, "操作前"):
            self.act("cell-get", row=1)
        self.client.RunSyntax.assert_not_called()
        self.viewer.IsEqualTo.side_effect = [True, False]
        with self.assertRaisesRegex(RuntimeError, "操作后"):
            self.act("cell-set", row=1, value=10)
        self.assertEqual(Run.load(self.run_job.root).s["edit_state"], "edit_unknown")
        self.viewer.Delete.assert_not_called()

    @unittest.skipUnless(find_spec("pyreadstat"), "需要 SAV 测试依赖")
    def test_save_rejects_stale_contents_even_at_the_expected_path(self):
        def stale(path):
            shutil.copyfile(self.source, path)
            self.doc.GetDocumentPath.return_value = path
            self.doc.IsModified.return_value = False
            self.editor["title"] = f"{Path(path).name} [{self.ds.name}]"

        self.doc.SaveAs.side_effect = stale
        self.act("cell-set", row=1, value=10)
        with self.assertRaisesRegex(AppError, "回读不一致"):
            self.act("save")
        with self.assertRaisesRegex(AppError, "回读不一致"):
            edits.reconcile(self.run_job)
        self.doc.SaveAs.assert_called_once()
        self.assertEqual(self.s["edit_state"], "save_unknown")
        self.assertEqual(Path(self.s["work"]), self.work)
        self.assertEqual(self.s["artifacts"], {})

    @unittest.skipUnless(find_spec("pyreadstat") and find_spec("pandas"), "需要 SAV 测试依赖")
    def test_save_interrupted_after_file_creation_is_verified_without_resaving(self):
        import pandas as pd
        import pyreadstat

        def save(path):
            frame = pd.DataFrame({"id": range(1, 7), "group": self.ds.cases.values})
            pyreadstat.write_sav(
                frame,
                path,
                column_labels=["", self.var.label],
                variable_format={k: "F8.0" for k in frame},
                variable_measure={k: "nominal" for k in frame},
            )
            self.doc.GetDocumentPath.return_value = path
            self.doc.IsModified.return_value = False
            self.editor["title"] = f"{Path(path).name} [{self.ds.name}]"

        def timeout(exe, action, **kw):
            self.bridge(exe, action, **kw)
            raise AppError(4, "超时")

        self.act("cell-set", row=1, value=42)
        self.act("variable-set", field="label", value="组别")
        self.doc.SaveAs.side_effect = save
        self.mock_call.side_effect = timeout
        with self.assertRaisesRegex(AppError, "超时"):
            self.act("save")
        saved = Run.load(self.run_job.root)
        self.assertEqual(saved.s["edit_state"], "save_unknown")
        with self.assertRaisesRegex(AppError, "save_unknown"):
            self.act("save")
        self.mock_call.side_effect = self.bridge
        self.doc.IsModified.return_value = True
        with self.assertRaises(RuntimeError):
            edits.reconcile(saved)
        self.assertEqual(saved.s["edit_state"], "save_unknown")
        self.doc.IsModified.return_value = False
        reply = edits.reconcile(saved)
        self.assertEqual(reply["edit_state"], "saved")
        self.assertEqual(saved.s["work"], reply["file"])
        self.assertEqual(data.describe(Path(reply["file"]))["variables"][1]["label"], "组别")
        self.assertEqual(digest(self.source), digest(self.work))
        self.assertNotEqual(saved.s["sha256"], saved.s["work_sha256"])
        self.doc.SaveAs.assert_called_once()
        saved.check_files()
        with self.assertRaises(AppError):
            edits.reconcile(saved)

    @unittest.skipUnless(find_spec("pyreadstat"), "需要 SAV 测试依赖")
    def test_timeout_no_change_restores_prior_state_without_adding_edits(self):
        def timeout(exe, action, **kw):
            self.bridge(exe, action, **kw)
            raise AppError(4, "超时")

        for state in ("clean", "saved", "dirty"):
            if state == "dirty":
                self.act("cell-set", row=2, value=8)
            self.s["edit_state"] = state
            self.mock_call.side_effect = timeout
            with self.assertRaisesRegex(AppError, "超时"):
                self.act("cell-set", row=1, value=1)
            self.mock_call.side_effect = self.bridge
            result = edits.reconcile(self.run_job)
            self.assertFalse(result["changed"])
            self.assertEqual(result["edit_state"], state)
            self.assertEqual(len(self.s.get("pending_edits", [])), int(state == "dirty"))
        self.assertEqual(self.ds.cases.writes, [((1, 1), 8)])

    @unittest.skipUnless(find_spec("pyreadstat") and find_spec("pandas"), "需要 SAV 测试依赖")
    def test_save_audits_other_cells_and_dictionary_even_when_edit_matches(self):
        import pandas as pd
        import pyreadstat

        target = self.work.with_name("edited.sav")
        self.act("cell-set", row=1, value=42)
        frame = pd.DataFrame({"id": range(1, 7), "group": self.ds.cases.values})
        defaults = dict(
            variable_format={k: "F8.0" for k in frame}, variable_measure={k: "nominal" for k in frame}
        )
        for change in [
            dict(variable_format={"id": "F8.2", "group": "F8.0"}),
            dict(variable_measure={"id": "ordinal", "group": "nominal"}),
            dict(column_labels=["被改动", ""]),
            dict(missing_ranges={"id": [2]}),
            dict(variable_value_labels={"id": {1: "不应存在"}}),
            dict(variable_display_width={"id": 20}),
            dict(file_label="变动"),
            dict(note="新增文件注释"),
        ]:
            with self.subTest(change=change):
                pyreadstat.write_sav(frame, str(target), **(defaults | change))
                with self.assertRaisesRegex(AppError, "回读不一致") as err:
                    edits._verify_saved(self.s, target)
                self.assertEqual(err.exception.code, 5)
        for column, row in [("id", 0), ("group", 1), ("group", 5)]:
            altered = frame.copy()
            altered.loc[row, column] = 100
            pyreadstat.write_sav(altered, str(target), **defaults)
            with self.assertRaisesRegex(AppError, f"{column} 的第 {row + 1} 行"):
                edits._verify_saved(self.s, target)
        self.assertEqual(digest(self.work), digest(self.source))

    @unittest.skipUnless(find_spec("pyreadstat"), "需要 SAV 测试依赖")
    def test_saved_roles_and_custom_attributes(self):
        target = self.work.with_name("edited.sav")
        original = self.work.read_bytes()
        marker = (999).to_bytes(4, "little") + bytes(4)

        def add(attributes):
            header = b"".join(x.to_bytes(4, "little") for x in (7, 18, 1, len(attributes)))
            target.write_bytes(original.replace(marker, header + attributes + marker, 1))

        self.s["pending_edits"] = []
        add(b"id:$@Role('0'\n)/group:$@Role('0'\n)")
        edits._verify_saved(self.s, target)
        add(b"id:$@Role('1'\n)")
        with self.assertRaisesRegex(AppError, "role"):
            edits._verify_saved(self.s, target)
        self.s["pending_edits"] = [
            dict(table_action="property", params=dict(variable="id", field="role", value="target"))
        ]
        edits._verify_saved(self.s, target)
        add(b"id:$@Role('1'\n)Question('new'\n)")
        with self.assertRaisesRegex(AppError, "attributes"):
            edits._verify_saved(self.s, target)


if __name__ == "__main__":
    unittest.main()
