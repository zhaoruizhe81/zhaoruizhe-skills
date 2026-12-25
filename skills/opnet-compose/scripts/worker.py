"""Run inside the isolated Windows job. Only this file invokes OPNET."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import snapshot
from capture import capture
from diagnostics import EnvironmentFailure, check_log

root = Path.cwd()
spec = json.loads(Path("manifest.json").read_text(encoding="utf-8"))
cfg = json.loads(Path("job.json").read_text())
opnet = Path(cfg["opnet"])
tools = opnet / "sys/pc_amd_win64/bin"
ref = opnet / "models/tutorial_ref/modeler"
std = [
    opnet / "models/std" / p
    for p in ("base", "traf_gen", "utilities/oms", "include", "links")
]
data = root / "models"
project = data / (spec.get("project", "docs") + ".project")
logs = root / "logs"
logs.mkdir()
env = os.environ.copy()
snap = root / "snapshots"
env["OPQ_DUMP"] = str(root / "native.jsonl")


def export_snapshot():
    snap.mkdir()
    graph = spec["version"] == 2
    tables = {"graph": []} if graph else {key: [] for key in snapshot.TABLES}
    for line in Path("native.jsonl").read_bytes().decode("mbcs").split("\n"):
        if line:
            row = json.loads(line)
            tables["graph" if graph else row.pop("section")].append(row)

    def digest(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    index = {
        "version": spec["version"],
        "models": {
            p.relative_to(data).as_posix(): digest(p)
            for p in data.rglob("*")
            if p.is_file() and p.name.endswith((".m", ".nd.d", ".lk.d", ".prj", ".seq"))
        },
        "tables": {},
    }
    for section, records in tables.items():
        path = snap / (section + ".json")
        path.write_text(
            json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        index["tables"][section] = digest(path)
    (snap / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    shutil.copyfile("manifest.json", snap / "manifest.json")
    return tables


def invoke(stage, command, cwd=root, marker=None, system=False):
    print(stage, flush=True)
    path = logs / (stage + ".log")
    timeout = 300 if spec.get("library") and stage.startswith("run-") else 90
    status = capture(stage, command, cwd, env, path, timeout)
    text = path.read_bytes().decode("utf-8", "replace")
    try:
        check_log(stage, text)
    except ValueError as exc:
        if system:
            raise EnvironmentFailure(str(exc)) from exc
        raise
    if status or (marker and marker not in text) or "Program Abort" in text:
        details = "\n".join(line for line in text.splitlines() if "OPQ" in line)
        missing = f", missing {marker!r}" if marker and marker not in text else ""
        raise (EnvironmentFailure if system else ValueError)(
            f"{stage}: exit {status}{missing}\n{details[-750:]}\n{text[-450:]}"
        )
    return text


def build():
    if cfg["action"] == "docs-index":
        from manual import index

        index(opnet / "doc/modeler", root / "results/manual", cfg["books"])
        return
    if shutil.disk_usage(root).free < 20 * 1024**3:
        raise EnvironmentFailure("less than 20 GiB free")
    for p in [
        *std,
        ref,
        Path(cfg["vc"]),
        *(tools / (x + ".exe") for x in ["op_mkema", "op_runsim", "op_cvov"]),
    ]:
        if not p.exists():
            raise EnvironmentFailure("missing " + str(p))
    for folder in (data, project, root / "results", root / "temp"):
        folder.mkdir(exist_ok=True)
    env["TEMP"] = env["TMP"] = str(root / "temp")
    Path("setup.cmd").write_text(
        '@echo off\ncall "' + cfg["vc"] + '" amd64 >nul || exit /b 2\nset\n',
        encoding="ascii",
    )
    # Environment variables may contain credentials. Never write this output to the job logs.
    vc = subprocess.check_output(
        ["cmd.exe", "/d", "/c", "setup.cmd"], timeout=20, env=env
    ).decode("mbcs", "replace")
    for line in vc.splitlines():
        k, _, v = line.partition("=")
        if k.upper() in (
            "INCLUDE",
            "LIB",
            "LIBPATH",
            "PATH",
            "VSINSTALLDIR",
            "VCINSTALLDIR",
            "WINDOWSSDKDIR",
        ):
            env[k.upper()] = v
    env["PATH"] = str(tools) + ";" + env["PATH"]
    invoke(
        "compile",
        [tools / "op_mkema.exe", "-mod_dirs", root, "-m", "star"],
        system=True,
    )

    def ema(mode, dirs):
        env["OPQ_MODE"] = mode
        invoke(
            mode,
            [root / "star.dev64.i0.em.x", "-mod_dirs", *dirs],
            dirs[0],
            "OPQ OK " + mode,
            mode == "doctor",
        )

    action = cfg["action"]
    if spec["version"] == 2:
        from graph_worker import run

        run(
            spec,
            action,
            ema,
            invoke,
            export_snapshot,
            opnet,
            tools,
            ref,
            std,
            data,
            project,
        )
        return
    if action == "catalog":
        import catalog

        def inspect_model(r):
            path = opnet / "models" / r["path"]
            env["OPQ_KIND"] = str(list(catalog.TYPES).index(r["ext"]))
            env["OPQ_NAME"] = r["name"]
            env["OPQ_MODE"] = "catalog"
            invoke(
                "catalog-" + str(len(list(logs.glob("catalog-*")))),
                [
                    root / "star.dev64.i0.em.x",
                    "-mod_dirs",
                    data,
                    path.parent,
                    *std,
                    opnet / "models/std/utilities/packet_analyzer",
                ],
                data,
                "OPQ OK catalog",
            )
            return json.loads(Path("native.jsonl").read_bytes().decode("mbcs"))

        catalog.collect(
            opnet / "models",
            root / "results/catalog.json",
            cfg["detail"],
            inspect_model,
        )
        return
    if action == "doctor":
        ema("doctor", [data, ref])
        sessions = subprocess.run(
            ["tasklist", "/fi", "imagename eq explorer.exe"],
            capture_output=True,
            timeout=10,
            check=False,
        )
        print(
            "Windows",
            os.environ["COMPUTERNAME"],
            "Explorer session:",
            b"explorer.exe" in sessions.stdout.lower(),
        )
        return
    if action == "build":
        ema("process", [data, ref])
        ema("build", [data, ref])
        ema("project", [data])
        ema("net", [data, *std])
        ema("sequences", [data, ref, *std])
        for p in data.glob(spec["project"] + "*.*"):
            if p.is_file() and p.name.endswith((".prj", ".nt.m", ".pb.m", ".seq")):
                p.rename(project / p.name)
    dirs = [project, data, *std]
    ema("snapshot", dirs)
    tables = export_snapshot()
    if action == "snapshot":
        return
    ema("inspect", dirs)
    report = snapshot.check(spec, tables)
    if not report["passed"]:
        raise ValueError("snapshot check: " + json.dumps(report["issues"][:4]))
    if action == "inspect":
        return
    runs = tables["sequences"]
    if [s["name"] for s in runs] != [s["name"] for s in spec["scenarios"]]:
        raise ValueError("unexpected simulation run or order")
    for s in runs:
        net = s["network"]
        vector = s["vector file"]
        args = []
        if len(s["arguments"]) != int(spec["interval_source"] == "promoted"):
            raise ValueError("sequence argument count")
        for arg in s["arguments"]:
            if arg["name"] != "*.*.src.Packet Interarrival Time":
                raise ValueError("unexpected sequence argument")
            args = ["-" + arg["name"], arg["value"]]
        invoke(
            "run-" + s["name"],
            [
                tools / "op_runsim.exe",
                "-mod_dirs",
                *dirs,
                "-net_name",
                net,
                "-duration",
                s["duration"],
                "-seed",
                s["seed"],
                "-noprompt",
                "-probe",
                s["probe file"],
                "-probe_error_enable",
                "TRUE",
                "-ov_file",
                vector,
                *args,
            ],
            project,
            "Simulation Completed",
        )
        invoke(
            "export-" + s["name"],
            [
                tools / "op_cvov.exe",
                "-mod_dirs",
                project,
                "-m",
                vector,
                "-vector_data",
                "TRUE",
                "-output_file_path",
                root / "results" / (s["name"] + ".csv"),
            ],
            project,
        )


code = 0
try:
    build()
except (EnvironmentFailure, OSError, subprocess.SubprocessError, ValueError) as exc:
    code = 1 if isinstance(exc, ValueError) else 2
    print(exc, file=sys.stderr)
finally:
    with ZipFile("output.zip", "w", ZIP_DEFLATED) as archive:
        for folder in (logs, data, root / "results", snap):
            for path in folder.rglob("*"):
                if path.is_file() and path.stat().st_size < 32 * 1024**2:
                    archive.write(path, path.relative_to(root))
sys.exit(code)
