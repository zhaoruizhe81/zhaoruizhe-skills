import json
import os
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import remote
import snapshot
from capture import capture
from delivery import fingerprints, gui_review, review, write_json
from diagnostics import WRITE_MESSAGES, EnvironmentFailure, check_log
from manifest import read, source_names, sources, unique, validate
from results import enforce, evaluate, time_average, vectors


def example(name="four"):
    return read(ROOT / f"examples/{name}.json")


def cli(*args, code=0):
    proc = subprocess.run(
        [str(ROOT / "opq"), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=460,
    )
    if proc.returncode != code:
        raise AssertionError(
            f"exit {proc.returncode}, expected {code}\n{proc.stdout}\n{proc.stderr}"
        )
    return proc.stdout + proc.stderr


class ManifestTests(unittest.TestCase):
    def test_rules(self):
        m = example("star")
        summary = {
            "light": {"received": 8, "up_pct": 1, "delay_s": 0.2},
            "busy": {"received": 80, "up_pct": 10, "delay_s": 0.3},
        }
        checks = evaluate(m, summary)
        self.assertEqual(len(checks), 4)
        enforce(checks)
        summary["busy"]["up_pct"] = 0.5
        with self.assertRaisesRegex(ValueError, "busy.up_pct"):
            enforce(evaluate(m, summary))
        for r in [
            {"value": True},
            {"value": float("nan")},
            {"value": 1, "operator": "="},
            {"reference": "busy"},
            {"value": 0, "reference": "light"},
            {"metric": "link_utilization", "value": 0},
            {"value": 1, "scenario": "missing"},
        ]:
            with self.subTest(r=r), self.assertRaisesRegex(ValueError, "assertions"):
                validate(
                    {**m, "assertions": [{"metric": "ete_delay", "operator": ">", **r}]}
                )

    def test_geometry(self):
        nodes = [
            {"kind": "node", "name": key, "x": x, "y": y}
            for key, x, y in [
                ("a", 0, 0),
                ("b", 12, 12),
                ("c", 0, 12),
                ("d", 12, 0),
                ("e", 0, 1),
            ]
        ]
        self.assertEqual(list(snapshot.overlaps(nodes)), [("e", "a")])
        links = [
            {"site a": a, "site b": b, "name": a + b} for a, b in ["ab", "cd", "bc"]
        ]
        self.assertEqual(list(snapshot.crossings(nodes, links)), [("cd", "ab")])

    def test_examples(self):
        for name, n, scenes in [("star", 8, 2), ("four", 4, 2), ("three", 6, 3)]:
            m = example(name)
            self.assertEqual(len(source_names(m)), 7 + 3 * scenes)
            self.assertIn(f"#define NODES {n}", remote.header(m))
            self.assertIn(f'#define MAX_ADDRESS "{n - 1}"', remote.header(m))
            self.assertIn(
                f"node_{m['statistics']['link_node']} <-> hub", remote.header(m)
            )

    def test_invalid_fields(self):
        for key, value in [
            ("version", 2),
            ("nodes", True),
            ("nodes", 17),
            ("prefix", "aux"),
            ("prefix", "a/b"),
            ("template", "mesh"),
            ("packet_bits", 31),
            ("interval_source", "auto"),
            ("project", "../x"),
            ("unexpected", 1),
        ]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                validate({**example(), key: value})
        with self.assertRaisesRegex(ValueError, "重复"):
            json.loads('{"k":1,"k":2}', object_pairs_hook=unique)

    def test_scenario_and_probe(self):
        for k, v in [
            ("name", "LOW"),
            ("iat_s", 0),
            ("duration_s", 1),
            ("seed", 0),
            ("iat_s", 1.5),
        ]:
            m = example()
            m["scenarios"][1][k] = v
            with self.assertRaisesRegex(ValueError, r"scenarios\[1\]." + k):
                validate(m)
        for key, value in [
            ("link_node", 4),
            ("compare_load", ["high", "low"]),
            ("compare_load", ["bad", "high"]),
        ]:
            m = example()
            m["statistics"][key] = value
            with self.assertRaisesRegex(ValueError, key):
                validate(m)

    def test_missing_and_cached(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            m = example()
            names = source_names(m)
            for name in names:
                path = folder / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(b"fixture")
            (folder / "quad_demo.project/old.dll").write_bytes(b"cache")
            self.assertEqual(list(sources(m, folder)), names)
            (folder / "quad_hub.nd.m").unlink()
            with self.assertRaisesRegex(ValueError, "quad_hub.nd.m"):
                sources(m, folder)
            self.assertIn(
                "已存在", cli("simulate", "examples/four.json", "--out", td, code=1)
            )

    def test_stale_results(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            write_json(d / "manifest.json", example())
            write_json(d / "fingerprints.json", fingerprints(d))
            (d / "results").mkdir()
            (d / "results/low.csv").write_text("stale")
            with self.assertRaisesRegex(ValueError, "已变化"):
                review(example(), d)


def sample(direction="", value="1"):
    obj = f"node_1 <-> hub [0] of pksw2 {direction}" if direction else "(global)"
    metric = "point-to-point.utilization" if direction else "ETE Delay"
    name = f"pksw2.node_1 <-> hub [0].{metric} {direction}" if direction else metric
    return f"Hierarchical name\t{name}\nObject\t{obj}\nStatistic\t{metric}\nFile\tt-low-DES-1\nNumber of values\t2\nSim time\tValue\n0\t{value}\n10\tVector end\n"


class EvidenceTests(unittest.TestCase):
    def test_capture_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "run.log"
            with self.assertRaisesRegex(EnvironmentFailure, "log limit"):
                capture(
                    "run-long",
                    [sys.executable, "-c", "print('X'*10000)"],
                    tmp,
                    None,
                    log,
                    5,
                    limit=128,
                )
            self.assertEqual(log.read_bytes(), b"X" * 128)

    def test_launcher_output(self):
        child = "import time; time.sleep(0.15); print('Simulation Completed')"
        launcher = f"import subprocess,sys; print('COUNT=12', flush=True); subprocess.Popen([sys.executable, '-c', {child!r}])"
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "run.log"
            self.assertEqual(
                capture(
                    "run-late", [sys.executable, "-c", launcher], tmp, None, log, 5
                ),
                0,
            )
            self.assertEqual(
                log.read_text().splitlines(), ["COUNT=12", "Simulation Completed"]
            )

    def test_replaced_archive(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            m = example()
            write_json(folder / "manifest.json", m)
            for name in source_names(m):
                path = folder / "models" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")
            write_json(folder / "fingerprints.json", fingerprints(folder))
            archive = folder / "quad_demo.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("original", "one")
            write_json(
                folder / "verification.json",
                {
                    "archive": archive.name,
                    "sha256": sha256(archive.read_bytes()).hexdigest(),
                },
            )
            with ZipFile(archive, "w") as z:
                z.writestr("replacement", "two")
            with (
                patch("delivery.analyse", return_value=({}, {})),
                self.assertRaisesRegex(ValueError, "交付包摘要不符"),
            ):
                review(m, folder)

    def test_gui_evidence_binding(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            archive = folder / "quad_demo.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("fixture", "test")
            record = folder / "review.json"
            note = {"sha256": "old", "scenarios": ["low", "high"], "topology": True}
            write_json(record, note)
            with self.assertRaisesRegex(ValueError, "交付包不匹配"):
                gui_review(example(), folder, record)
            note["sha256"] = sha256(archive.read_bytes()).hexdigest()
            write_json(record, note)
            with self.assertRaisesRegex(ValueError, "topology.png"):
                gui_review(example(), folder, record)

    def test_vector_end_and_unequal_periods(self):
        trace = vectors(sample() + sample("-->") + sample("<--"), "t-low", 1, 10)
        self.assertEqual(trace["delay_s"], [(0, 1)])
        self.assertEqual(time_average([(0, 0), (2, 50)], 10), 40)

    def test_bad_vectors(self):
        good = sample() + sample("-->") + sample("<--")
        for text, reason in [
            ("Execution.Time", "缺少统计"),
            (sample(), "缺少统计"),
            (sample("-->", "0"), "无有效流量"),
            (sample(value="nan"), "越界"),
            (good + sample(), "重复"),
            (
                good.replace("0\t1\n", "").replace("values\t2", "values\t1"),
                "无有效流量",
            ),
            (good.replace("10\tVector end\n", ""), "截断"),
            (good.replace("t-low", "t-high"), "其他场景"),
            (good.replace("Object\tnode_1", "Object\tnode_0"), "对象"),
            (good.replace("values\t2", "values\t3"), "样本数"),
        ]:
            with (
                self.subTest(reason=reason),
                self.assertRaisesRegex(ValueError, "t-low.*" + reason),
            ):
                vectors(text, "t-low", 1, 10)

    def test_license_and_stage(self):
        for text in ("", "\r\n\a "):
            with self.assertRaisesRegex(ValueError, "run-c: empty simulation log"):
                check_log("run-c", text)
        self.assertEqual(check_log("compile", ""), 0)
        with self.assertRaisesRegex(EnvironmentFailure, "license unavailable"):
            check_log("doctor", "License Not Obtained")
        for stage, msg in WRITE_MESSAGES.items():
            text = "<<< Recoverable Error >>>\n * Error: " + msg + "\n"
            self.assertEqual(check_log(stage, text), 1)
            with self.assertRaisesRegex(ValueError, "inspect"):
                check_log("inspect", text)
            with self.assertRaisesRegex(ValueError, "unrecognized"):
                check_log(stage, text.replace(msg, "unrecognized"))
        with self.assertRaisesRegex(ValueError, "run-low"):
            check_log(
                "run-low", "Unable to load specified distribution\nSimulation Completed"
            )


@unittest.skipUnless(
    os.getenv("OPQ_INTEGRATION") == "1", "requires licensed Windows OPNET"
)
class NativeTests(unittest.TestCase):
    def test_native_corruption(self):
        # Modify only the writer in a throwaway job. The reader checks the saved native file.
        for old, new, error in [
            (
                "wire(m,2*i+1,proc,i,tx,0,check);",
                "if(check || !hub || i!=3) wire(m,2*i+1,proc,i,tx,0,check);",
                "packet stream count",
            ),
            (
                'channel(m,tx),"packet formats",FORMAT,check',
                'channel(m,tx),"packet formats",check ? FORMAT : "wrong",check',
                "packet formats",
            ),
        ]:
            with tempfile.TemporaryDirectory() as td, self.subTest(error=error):
                tmp = Path(td)
                (tmp / "ema").mkdir()
                (tmp / "ema/snapshot.h").write_bytes(
                    (remote.HERE / "ema/snapshot.h").read_bytes()
                )
                for name in [
                    "worker.py",
                    "capture.py",
                    "diagnostics.py",
                    "snapshot.py",
                    "manifest.py",
                ]:
                    (tmp / name).write_bytes((remote.HERE / name).read_bytes())
                src = (remote.HERE / "ema/star.em.c").read_text()
                self.assertEqual(src.count(old), 1)
                (tmp / "ema/star.em.c").write_text(src.replace(old, new))
                with (
                    patch.object(remote, "HERE", tmp),
                    self.assertRaisesRegex(ValueError, error),
                ):
                    remote.run(example(), tmp / "job", "build")
                self.assertIn(error, (tmp / "job/logs/inspect.log").read_text())
                self.assertFalse((tmp / "job/logs/run-low.log").exists())
                raw = tmp / "job/snapshots"
                views = tmp / "views"
                cli("render", raw, "--out", views, code=1)
                findings = json.loads((views / "check.json").read_text())
                self.assertFalse(findings["passed"])
                self.assertIn("#bd3637", (views / "hub.svg").read_text())
                if error == "packet stream count":
                    self.assertIn("缺少包流", (views / "hub.svg").read_text())
                    self.assertIn("strm_7", {r["object"] for r in findings["issues"]})
                else:
                    self.assertIn("packet formats", str(findings))

    def test_deliveries(self):
        (ROOT / "build").mkdir(exist_ok=True)
        out = Path(tempfile.mkdtemp(prefix="acceptance-", dir=ROOT / "build"))
        print("验收目录", out, flush=True)
        for case, received in [
            ("star", [96, 992]),
            ("four", [60, 592]),
            ("three", [90, 270, 1068]),
        ]:
            with self.subTest(case=case):
                m = example(case)
                folder = out / case
                args = (f"examples/{case}.json", "--out", folder)
                cli("compose", *args)
                cli("verify", *args)
                self.assertIn("L3", cli("verify", *args, "--level", "L3"))
                cli("verify", *args, "--level", "L4", code=3)
                cli("check", folder / "snapshots", "--models", folder / "models")
                for svg in (folder / "preview").glob("*.svg"):
                    ElementTree.parse(svg)
                cli("verify", *args, "--require-gui", code=3)
                report = json.loads((folder / "verification.json").read_text())
                self.assertEqual(
                    [row["received"] for row in report["summary"].values()], received
                )
                p = m["project"]
                self.assertEqual(report["level"], "L3")
                if case == "star":
                    self.assertEqual(len(report["assertions"]), 4)
                    self.check_offline(out, folder, m)
                with ZipFile(folder / report["archive"]) as archive:
                    members = set(archive.namelist())
                    self.assertTrue(
                        all(p + "/" + x in members for x in source_names(m))
                    )
                    for suffix, flag in [
                        (".pr.obj", "compiled"),
                        (".csv", "csv"),
                        (".svg", "graphs"),
                    ]:
                        self.assertEqual(
                            any(x.endswith(suffix) for x in members),
                            m["delivery"][flag],
                        )
                print(case, received, flush=True)

    def check_offline(self, out, folder, m):
        fresh = out / "fresh"
        cli(
            "snapshot",
            "examples/star.json",
            "--models",
            folder / "models",
            "--out",
            fresh,
        )
        self.assertEqual(
            snapshot.load(fresh, m), snapshot.load(folder / "snapshots", m)
        )
        tables = snapshot.load(fresh, m)
        node = next(r for r in tables["node_proc"] if r.get("name") == "init")
        node["Enter Execs"][0] = 'address_dist=op_dist_load("uniform_int",0,99);'
        tables["sequences"][0]["duration"] = 1
        tables["probes"][1]["link"] = "absent"
        issues = snapshot.check(m, tables)["issues"]
        for text in ["目的地址", "duration", "absent"]:
            self.assertIn(text, str(issues))
        file = fresh / "hub.json"
        file.write_bytes(file.read_bytes() + b" ")
        self.assertIn("快照摘要不符", cli("check", fresh, code=1))
        config = out / "recheck.json"
        m["assertions"] = [
            {"metric": "received_packets", "operator": ">", "value": 500}
        ]
        write_json(config, m)
        with patch.dict(os.environ, {"OPQ_HOST": "invalid host"}):
            self.assertIn(
                "light.received",
                cli("replay", config, "--from", folder, "--out", out / "fail", code=1),
            )
            self.assertFalse(
                json.loads((out / "fail/replay.json").read_text())["passed"]
            )
            m["assertions"][0]["value"] = 50
            write_json(config, m)
            cli("replay", config, "--from", folder, "--out", out / "pass")
            ElementTree.parse(out / "pass/delay_s.svg")
            m["packet_bits"] = 8192
            write_json(config, m)
            self.assertIn(
                "仿真参数已变化",
                cli("replay", config, "--from", folder, "--out", out / "stale", code=1),
            )
