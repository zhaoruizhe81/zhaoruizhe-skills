import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import catalog
import snapshot
from graph import plan
from manifest import read, source_names
from native import generate
from render import panel_points
from results import analyse, enforce, evaluate
from test_opq import ROOT, cli, example


class GraphTests(unittest.TestCase):
    def test_dense_labels(self):
        items = [{"name": str(i), "x": i % 12, "y": i // 12} for i in range(64)]
        pts, span = panel_points(items, 835, 200, 182, 92)
        self.assertEqual(len(pts), len(items))
        for key, (x, y) in pts.items():
            self.assertTrue(0 <= y <= span)
            for other, (a, b) in pts.items():
                if key != other:
                    self.assertTrue(abs(x - a) >= 182 or abs(y - b) >= 92)

    def test_layout_and_ports(self):
        m = example("mesh")
        for method in ("auto", "ring", "radial", "grid", "layered"):
            m["layout"] = method
            m["nodes"][1]["at"] = [0, 0]
            g = plan(m)
            self.assertEqual(g, plan(m))
            self.assertEqual(g["layout"]["lan"]["overlaps"], 0)
            objects = {r["name"]: r for r in g["network"]}
            self.assertEqual([objects["b"][k] for k in ("x", "y")], [0, 0])
            self.assertEqual(objects["a <-> c"]["transmitter a"], "a.tx0")
            self.assertEqual(objects["a <-> b"]["receiver a"], "a.rx1")
        m["nodes"][0]["at"] = [0, 1]
        with self.assertRaisesRegex(ValueError, "重叠"):
            plan(m)

    def test_subnets(self):
        g = plan(example("branches"))
        self.assertEqual(set(g["layout"]), {"east", "west", "top"})
        edge = next(r for r in g["network"] if r["name"] == "a <-> d")
        self.assertEqual(
            (edge["subnet"], edge["site a"], edge["site b"]), ("top", "east", "west")
        )
        self.assertEqual(edge["receiver b"], "west.d.rx0")

    def test_invalid_graphs(self):
        for case, path, value in [
            ("mesh", ["links", 0, "from_port"], 0),
            ("mesh", ["links", 1, "to"], "absent"),
            ("mesh", ["nodes", 0, "id"], "LAN"),
            ("branches", ["subnets", 1, "id"], "East"),
            ("timer", ["processes", 0, "states", 1, "initial"], True),
            ("timer", ["processes", 0, "transitions", 0, "to"], "init"),
            ("timer", ["processes", 0, "transitions", 0, "to"], "unknown"),
            ("timer", ["processes", 0, "variables", 0, "type"], "unknown"),
            ("queue", ["node_models", 0, "streams", 1, 0], "src:0"),
            ("queue", ["node_models", 0, "modules", 1, "capacity"], 0),
            ("queue", ["scenarios", 0, "arguments"], {}),
        ]:
            with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                m = example(case)
                obj = m
                for k in path[:-1]:
                    obj = obj[k]
                obj[path[-1]] = value
                plan(m)

    def test_process_and_queue(self):
        m = example("timer")
        g = plan(m)
        self.assertIn("tm_clock.pr.m", source_names(m))
        self.assertIn("int\t\\ticks;", g["processes"]["tm_clock"][0]["state vars"])
        self.assertIn("OBJ_PR_TRANS", generate(m))
        with self.assertRaisesRegex(ValueError, "CLOCK_STEP"):
            enforce(evaluate(m, {}, {"test": ["CLOCK_STEP=4"]}))
        queue = generate(example("queue"))
        for token in (
            "OBJ_ND_STATWIRE",
            "OBJ_ND_SUBQ",
            "constant (2)",
            "[0].queue size (packets)",
        ):
            self.assertIn(token, queue)

    def test_library_chain(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            base = folder / "std"
            base.mkdir()
            for name in ("station.nd.d", "base.nd.m", "cable.lk.m"):
                (base / name).touch()

            def inspect(row):
                if row["name"] == "station":
                    return {"parent": "base"}
                return {"receivers": ["input"], "transmitters": ["output"]}

            catalog.collect(
                base, folder / "catalog.json", ["station", "missing", "cable"], inspect
            )
            self.assertIn(
                "missing", json.loads((folder / "catalog.json").read_text())["failures"]
            )
            m = example("mesh")
            m["nodes"] = [{"id": k, "model": "station"} for k in ("a", "b")]
            m["links"] = [{"from": "a", "to": "b", "model": "cable"}]
            catalog.bind(m, folder)
            self.assertEqual(plan(m)["network"][-1]["receiver a"], "a.input")
            m["library"]["station"]["tx"] = []
            with self.assertRaisesRegex(ValueError, "端口"):
                catalog.bind(m, folder)


@unittest.skipUnless(
    os.getenv("OPQ_INTEGRATION") == "1", "requires licensed Windows OPNET"
)
class GraphNativeTests(unittest.TestCase):
    def test_graphs(self):
        (ROOT / "build").mkdir(exist_ok=True)
        out = Path(tempfile.mkdtemp(prefix="graphs-", dir=ROOT / "build"))
        print("通用验收目录", out, flush=True)
        lib = out / "library"
        cli("catalog", "--out", lib)
        self.assertIn(
            "ethernet16_switch", cli("search", "ethernet16_switch", "--catalog", lib)
        )
        device = json.loads(cli("device", "ethernet16_switch", "--catalog", lib))
        self.assertEqual(len(device["detail"][-1]["receivers"]), 16)
        self.assertIn("Start Time", cli("attrs", "simple_source", "--catalog", lib))
        speed = json.loads(
            cli("attr", "100BaseT", "Propagation Speed", "--catalog", lib)
        )
        self.assertEqual(speed["resolved_default"], 175500000)
        fields = json.loads(cli("schema", "simple_source", "--catalog", lib))["fields"]
        self.assertEqual(fields["Start Time"]["resolved_default"], 10)
        for case in (
            "queue",
            "branches",
            "timer",
            "mesh",
            "ethernet",
            "attributes",
            "derived",
            "units",
        ):
            with self.subTest(case=case):
                folder = out / case
                args = [f"examples/{case}.json"]
                if case == "ethernet":
                    args += ["--catalog", lib]
                if case in ("derived", "units"):
                    config = out / (case + ".json")
                    if case == "derived":
                        model = json.loads(
                            (ROOT / "examples/ethernet.json").read_text()
                        )
                        model["links"][0]["attributes"] = {
                            "Propagation Speed": {"symbol": "Speed of Light"}
                        }
                    else:
                        model = example("queue")
                        model["node_models"][0]["modules"][0]["attributes"].update(
                            {
                                "Start Time": {"value": 3000, "unit": "ms"},
                                "Stop Time": 17,
                                "Packet Size": {
                                    "unit": "bytes",
                                    "distribution": {"name": "constant", "args": [64]},
                                },
                                "Packet Format": {"ref": "packet:format"},
                            }
                        )
                        model["node_models"][0]["modules"][1]["attributes"] = {
                            "priority": 3
                        }
                    config.write_text(json.dumps(model))
                    args = [config, "--catalog", lib]
                cli("compose", *args, "--out", folder)
                spec = folder / "manifest.json"
                m = read(spec)
                report = json.loads((folder / "verification.json").read_text())
                self.assertTrue(report["identical_events"])
                self.assertNotIn("identical_vectors", report)
                cli("verify", spec, "--out", folder, "--level", "L3")
                cli("check", folder / "snapshots", "--models", folder / "models")
                with ZipFile(folder / (m["project"] + ".zip")) as z:
                    for name in source_names(m):
                        self.assertIn(m["project"] + "/" + name, z.namelist())
                    self.assertIn(m["project"] + "/结构/network.svg", z.namelist())
                for f in (folder / "preview").glob("*.svg"):
                    ElementTree.parse(f)
                summary, traces = analyse(m, folder)
                print(case, summary, flush=True)
                if case == "derived":
                    rows = snapshot.load(folder / "snapshots", m)["graph"]
                    child = next(r for r in rows if r["section"] == "derived")
                    self.assertEqual(
                        child["assignments"]["Propagation Speed"], 300000000
                    )
                    self.assertEqual(
                        [
                            r["model"]
                            for r in rows
                            if r["section"] == "network" and r["kind"] == "link"
                        ],
                        [child["model_name"], "100BaseT"],
                    )
                if case == "units":
                    self.assertEqual(
                        [s for s in traces["slow"] if s.startswith("DELIVERED")],
                        [
                            "DELIVERED 3.250000",
                            "DELIVERED 8.250000",
                            "DELIVERED 13.250000",
                        ],
                    )
                if case == "attributes":
                    self.assertEqual(
                        traces,
                        {
                            "first": ["COUNT=8 GAIN=1.25"],
                            "second": ["COUNT=12 GAIN=1.25"],
                        },
                    )
                    rows = snapshot.load(folder / "snapshots", m)["graph"]
                    cells = {
                        r["name"]: r["value"]
                        for r in rows
                        if r["kind"] == "attribute" and r["module"] == "core"
                    }
                    self.assertEqual(cells["Label"], "top.lan.n1")
                    self.assertTrue(cells["Enabled"])
                    cells["Rows"][1]["Options"][1]["Index"] = 99
                    self.assertFalse(snapshot.check(m, {"graph": rows})["passed"])
                if case == "timer":
                    self.assertEqual(
                        traces["test"], [f"CLOCK_STEP={i}" for i in range(1, 6)]
                    )
                    m["scenarios"][0]["expect"] = "CLOCK_STEP=6"
                    cfg = out / "again.json"
                    cfg.write_text(json.dumps(m))
                    with patch.dict(os.environ, {"OPQ_HOST": "bad host"}):
                        self.assertIn(
                            "CLOCK_STEP=6",
                            cli(
                                "replay",
                                cfg,
                                "--from",
                                folder,
                                "--out",
                                out / "fail",
                                code=1,
                            ),
                        )
                if case == "queue":
                    rows = snapshot.load(folder / "snapshots", m)["graph"]
                    paths = {
                        r["name"]: len(r["path"])
                        for r in rows
                        if r["kind"] in ("stream", "statwire")
                    }
                    self.assertEqual(paths, {"strm_0": 2, "strm_1": 2, "stat_0": 3})
                    for key, count in [("slow", 7), ("fast", 16)]:
                        values = traces[key]
                        self.assertEqual(values.count("STAT_EVENT"), count * 2)
                        for prefix in ("ENQUEUED", "DELIVERED"):
                            self.assertEqual(
                                sum(v.startswith(prefix) for v in values), count
                            )
                if case == "mesh":
                    self.assertEqual(summary["baseline"]["received"], 10)
                    fresh = out / "fresh"
                    cli("snapshot", spec, "--models", folder / "models", "--out", fresh)
                    tables = snapshot.load(fresh, m)
                    self.assertEqual(tables, snapshot.load(folder / "snapshots", m))
                    next(r for r in tables["graph"] if r["kind"] == "link")[
                        "receiver a"
                    ] = "broken"
                    self.assertFalse(snapshot.check(m, tables)["passed"])
                if case == "ethernet":
                    links = [
                        r
                        for r in snapshot.load(folder / "snapshots", m)["graph"]
                        if r["kind"] == "link"
                    ]
                    self.assertEqual([e["rate"] for e in links], [100000000, 100000000])
