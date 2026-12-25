import hashlib
import json
import os
import re
import subprocess
import uuid
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent


def header(m):
    rows = [
        f'#define PREFIX "{m["prefix"]}"',
        f'#define PROJECT "{m["project"]}"',
        "#define PROMOTED " + str(int(m["interval_source"] == "promoted")),
        f"#define NODES {m['nodes']}",
        f'#define MAX_ADDRESS "{m["nodes"] - 1}"',
        f'#define BITS "{m["packet_bits"]}"',
        f'#define PROBE_LINK "node_{m["statistics"]["link_node"]} <-> hub"',
        "static Run runs[] = {",
    ]
    for s in m["scenarios"]:
        rows.append(
            f'    {{"{s["name"]}","{m["project"]}-{s["name"]}",'
            f"{s['iat_s']},{s['seed']},{s['duration_s']}.0}},"
        )
    return "\n".join(rows + ["};", ""])


def command(*args, timeout=45, check=True):
    result = subprocess.run(
        args,
        timeout=timeout,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if check and result.returncode:
        raise OSError((result.stderr or result.stdout or str(args))[-2000:])
    return result


def run(m, folder, action, sources=None, *, extra=None):
    host = os.environ.get("OPQ_HOST")
    if host is None:
        config = Path.home() / ".config/opnet-compose/host"
        host = config.read_text(encoding="utf-8").strip() if config.is_file() else ""
    if not host:
        raise OSError(
            "请设置 OPQ_HOST 或在 ~/.config/opnet-compose/host 中填写 Windows SSH 主机"
        )
    base = os.environ.get("OPQ_WORK", "E:/opq")
    cfg = {
        "action": action,
        "opnet": os.environ.get("OPQ_OPNET", "E:/Tools/OPNET14.5/14.5.A"),
        "vc": os.environ.get("OPQ_VC", "E:/Tools/VS2010/VC/vcvarsall.bat"),
    }
    if extra:
        cfg.update(extra)
    if not re.fullmatch(r"[\w][\w.@-]*", host) or not re.fullmatch(
        r"[A-Za-z]:/[\w./-]+", base
    ):
        raise OSError("invalid OPQ_HOST or OPQ_WORK")
    job = base + "/job_" + uuid.uuid4().hex[:14]
    folder.mkdir(parents=True, exist_ok=False)
    bundle = folder / "input.zip"
    with ZipFile(bundle, "w", ZIP_DEFLATED) as z:
        z.write(HERE / "worker.py", "worker.py")
        z.write(HERE / "capture.py", "capture.py")
        z.write(HERE / "diagnostics.py", "diagnostics.py")
        z.write(HERE / "snapshot.py", "snapshot.py")
        z.write(HERE / "manifest.py", "manifest.py")
        z.write(HERE / "ema/star.em.c", "star.em.c")
        z.write(HERE / "ema/snapshot.h", "snapshot.h")
        z.write(Path(__file__).parent / "ema/catalog.h", "catalog.h")
        z.write(Path(__file__).parent / "catalog.py", "catalog.py")
        if action == "docs-index":
            z.write(HERE / "manual.py", "manual.py")
        elif m.get("version") == 2:
            from native import generate

            z.writestr("graph.h", generate(m))
            z.writestr(
                "config.h",
                "#define GRAPH_V2 1\n"
                + header(
                    {
                        "prefix": m["prefix"],
                        "project": m["project"],
                        "nodes": 2,
                        "packet_bits": 32,
                        "interval_source": "subnet_user_id",
                        "statistics": {"link_node": 0},
                        "scenarios": [
                            {**s, "name": s["id"], "iat_s": 1} for s in m["scenarios"]
                        ],
                    }
                ),
            )
            z.write(Path(__file__).parent / "graph_worker.py", "graph_worker.py")
            z.write(Path(__file__).parent / "layout.py", "layout.py")
            z.write(Path(__file__).parent / "graph.py", "graph.py")
            z.write(Path(__file__).parent / "attributes.py", "attributes.py")
        else:
            z.writestr("config.h", header(m))
        z.writestr("manifest.json", json.dumps(m))
        z.writestr("job.json", json.dumps(cfg))
        for name, p in (sources or {}).items():
            z.write(p, "models/" + name)

    def ssh(line, **kw):
        return command("ssh", "-oBatchMode=yes", "-oConnectTimeout=8", host, line, **kw)

    def transfer(file, upload):
        paths = [str(file), f"{host}:{job}/{file.name}"]
        command("scp", "-q", "-oBatchMode=yes", *(paths if upload else paths[::-1]))
        if (
            ssh(f"sha256sum {job}/{file.name}").stdout.split()[0]
            != hashlib.sha256(file.read_bytes()).hexdigest()
        ):
            raise OSError("checksum mismatch: " + file.name)

    ssh(f"mkdir -p {base} && mkdir {job}")
    print(host, job, flush=True)
    (folder / "remote.txt").write_text(f"{host} {job}\n")
    try:
        transfer(bundle, True)
        ssh(f"cd {job} && python -m zipfile -e input.zip .")
        result = ssh(
            f"cd {job} && python worker.py",
            timeout=180
            + (330 if m.get("library") else 190) * len(m.get("scenarios", [])),
            check=False,
        )
        (folder / "worker.log").write_text(result.stdout + result.stderr)
        if result.returncode not in (0, 1, 2):
            raise OSError(
                f"Windows 任务中断，退出码 {result.returncode}，末尾记录 {(result.stdout + result.stderr)[-600:]}"
            )
        output = folder / "output.zip"
        transfer(output, False)
        with ZipFile(output) as z:
            if sum(f.file_size for f in z.infolist()) > 128 * 1024**2 or z.testzip():
                raise OSError("invalid job output")
            z.extractall(folder)
        if result.returncode:
            raise (ValueError if result.returncode == 1 else OSError)(
                result.stdout + result.stderr
            )
        print(result.stdout.strip())
    finally:
        if os.getenv("OPQ_KEEP") != "1":
            try:
                cleanup = ssh(f"rm -rf -- {job}", check=False)
                if cleanup.returncode:
                    print("远端目录清理失败", job, cleanup.stderr)
            except (OSError, subprocess.SubprocessError) as exc:
                print("远端目录清理失败", job, exc)
