import json
import tempfile
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import remote
import snapshot
from diagnostics import generator_notes
from manifest import require, source_names, sources
from render import render
from results import analyse, enforce, evaluate, plot


def write_json(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def fingerprints(folder):
    paths = [folder / "manifest.json"]
    for sub in ("logs", "models", "results", "snapshots"):
        paths.extend(sorted((folder / sub).rglob("*")))
    return {
        p.relative_to(folder).as_posix(): sha256(p.read_bytes()).hexdigest()
        for p in paths
        if p.is_file()
    }


def review(m, folder, *, reassess=False):
    for name in ("manifest.json", "fingerprints.json"):
        require((folder / name).is_file(), "缺少本次构建记录 " + name)
    require(
        json.loads((folder / "manifest.json").read_text()) == m,
        "清单已变化，请使用新目录重新仿真",
    )
    stored = json.loads((folder / "fingerprints.json").read_text())
    require(stored == fingerprints(folder), "模型、原生结果或日志已变化，请重新仿真")
    sources(m, folder / "models")
    summary, traces = analyse(m, folder)
    report = folder / "verification.json"
    archive = folder / (m["project"] + ".zip")
    if report.exists() or archive.exists():
        require(report.is_file() and archive.is_file(), "交付包或复跑记录缺失")
        info = json.loads(report.read_text(encoding="utf-8"))
        require(
            isinstance(info, dict)
            and info.get("archive") == archive.name
            and info.get("sha256") == sha256(archive.read_bytes()).hexdigest(),
            "交付包摘要不符",
        )
        require(
            info.get("summary") == summary
            and info.get(
                "identical_events" if m.get("version") == 2 else "identical_vectors"
            )
            is True,
            "交付包复跑记录不符",
        )
        relative = info.get("clean_replay")
        require(
            isinstance(relative, str)
            and (folder / relative).resolve().is_relative_to(folder.resolve())
            and (folder / relative).name == "replay",
            "复跑目录无效",
        )
        replay = folder / relative
        require(
            info.get("replay_files") == fingerprints(replay), "复跑证据缺失或已变化"
        )
        require(analyse(m, replay) == (summary, traces), "复跑结果不一致")
        if (folder / "snapshots").exists() or "level" in info:
            replay_tables, _ = snapshot.verify(m, replay)
            original_tables, structure = snapshot.verify(m, folder)
            require(
                info.get("level") == "L3"
                and info.get("structure") == structure
                and original_tables == replay_tables
                and info.get("assertions") == evaluate(m, summary, traces),
                "复跑级别或断言记录不符",
            )
    elif (folder / "snapshots").exists():
        snapshot.verify(m, folder)
    if not reassess:
        enforce(evaluate(m, summary, traces))
    return summary, traces


def reassess(m, folder, out):
    from manifest import read

    original = read(folder / "manifest.json")

    def fixed(spec):
        if spec.get("version") == 2:
            return dict(
                spec,
                scenarios=[
                    {k: v for k, v in s.items() if k != "expect"}
                    for s in spec["scenarios"]
                ],
            )
        return {k: v for k, v in spec.items() if k not in ("assertions", "delivery")}

    require(
        fixed(m) == fixed(original),
        "仿真参数已变化，仅允许离线修改断言和交付选项",
    )
    require(not out.exists(), "复判输出路径已存在")
    summary, traces = review(original, folder, reassess=True)
    checks = evaluate(m, summary, traces)
    out.mkdir(parents=True)
    write_json(
        out / "replay.json",
        {
            "source": str(folder.resolve()),
            "source_fingerprints_sha256": sha256(
                (folder / "fingerprints.json").read_bytes()
            ).hexdigest(),
            "summary": summary,
            "assertions": checks,
            "passed": all(r["passed"] for r in checks),
        },
    )
    write_json(out / "manifest.json", m)
    if m.get("delivery", {}).get("graphs"):
        for key in ("delay_s", "up_pct", "down_pct"):
            (out / (key + ".svg")).write_text(plot(m, traces, key), encoding="utf-8")
    enforce(checks)
    return summary


def gui_review(m, folder, record):
    """Check the operator's evidence binding, without claiming to interpret images."""
    archive = folder / (m["project"] + ".zip")
    require(archive.is_file(), "界面验收需要已复跑的交付包")
    note = json.loads(record.read_text(encoding="utf-8-sig"))
    require(
        isinstance(note, dict)
        and note.get("sha256") == sha256(archive.read_bytes()).hexdigest(),
        "界面记录与交付包不匹配",
    )
    required = ["topology", "hub", "delay_s", "up_pct", "down_pct"]
    if m.get("version") == 2:
        required = ["topology", "simulation"]
        if any(s.get("arguments") for s in m["scenarios"]):
            required.append("promoted")
    elif m["interval_source"] == "promoted":
        required.append("promoted")
    for key in required:
        require(note.get(key) is True, "界面待确认 " + key)
        file = record.parent / (key + ".png")
        require(
            file.is_file()
            and file.stat().st_size > 100
            and file.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"),
            "缺少界面截图 " + file.name,
        )
    require(
        note.get("scenarios") == [s.get("id", s.get("name")) for s in m["scenarios"]],
        "界面核对的场景列表不符",
    )


def guide(m, summary):
    p = m["project"]
    if m["version"] == 2:
        lines = [
            p + " / OPNET Modeler 14.5.A",
            f"完整解压并将工程根目录和标准库加入模型搜索路径。打开 {p}.project/{p}.prj。",
            "按场景使用 .seq 中的运行参数。结构图来自 EMA 回读。结果以事件数和运行日志为准，本工程未配置统计探针。",
        ]
        for s in m["scenarios"]:
            lines.extend(
                [
                    "",
                    f"{s['id']}　时长 {s['duration_s']} 秒，种子 {s['seed']}，事件数 {summary[s['id']]['events']}",
                ]
            )
            lines.extend(f"{k} = {v}" for k, v in s.get("arguments", {}).items())
        return "\r\n".join(lines) + "\r\n"
    node = m["statistics"]["link_node"]
    lines = [
        p + " / OPNET Modeler 14.5.A",
        "",
        "完整解压，保留模型与 .project 目录的相对位置。将模型目录加入模型搜索路径并保留标准库。",
        f"在 Modeler 中打开 {p}.project 下的 {p}.prj，进入 pksw2 子网。",
        "在 Scenarios 中切换场景，按下列时长和种子运行。",
    ]
    if m["interval_source"] == "promoted":
        lines += [
            "标准源从第 10 秒发包。每个场景的 .seq 保存提升属性参数。",
            "使用对应的仿真序列，或在 Configure/Run DES（Advanced）中设置",
            "所有终端的 src.Packet Interarrival Time 为 constant (秒数)。单独加载网络不含本次覆盖值。",
        ]
    else:
        lines += [
            "终端进程读取子网 pksw2 的 user id 作为整数发包间隔，首包在一个间隔后发出。"
        ]
    for s in m["scenarios"]:
        v = summary[s["name"]]
        lines += [
            "",
            f"{s['name']}　间隔 {s['iat_s']} 秒，时长 {s['duration_s']} 秒，种子 {s['seed']}",
            f"收包 {v['received']}，平均端到端时延 {v['delay_s']:.6f} 秒。",
            f"node_{node} 到 hub 时间平均利用率 {v['up_pct']:.6f}%，反向 {v['down_pct']:.6f}%。",
        ]
    lines += [
        "",
        "DES → Results → Compare Results → DES Graphs，勾选各场景并叠加曲线。",
        "Global Statistics → ETE Delay，选择 As Is。",
        f"Object Statistics → pksw2 → node_{node} <-> hub [0] → point-to-point，",
        "选择 utilization --> 或 utilization <--，显示方式为 time_average。",
    ]
    if m["delivery"]["graphs"]:
        lines += [
            "结果目录的 SVG 由仿真向量绘制。结构目录的 SVG 来自 EMA 对原生模型的回读，按场景分别出图。"
        ]
    return "\r\n".join(lines) + "\r\n"


def package(m, folder):
    summary, traces = review(m, folder)
    tables, structure = snapshot.verify(m, folder)
    checks = evaluate(m, summary, traces)
    p = m["project"]
    settings = m.get("delivery", {"compiled": False, "csv": False, "graphs": True})
    selected = sources(m, folder / "models")
    if settings["compiled"]:
        for role in ("hub", "node"):
            for ext in ("pr.c", "dev64.i0.pr.obj"):
                name = f"{m['prefix']}_{role}_proc.{ext}"
                selected[name] = folder / "models" / name
    for s in m["scenarios"]:
        name = s["id" if m["version"] == 2 else "name"]
        base = f"{p}.project/{p}-{name}"
        selected[base + "-DES-1.ov"] = folder / "models" / (base + "-DES-1.ov")
        if settings["compiled"]:
            for ext in ("dll", "exp", "lib"):
                path = base + ".dev64.i0.nt." + ext
                selected[path] = folder / "models" / path
        if settings["csv"]:
            selected[f"结果/{name}.csv"] = folder / f"results/{name}.csv"
        selected[f"结果/{name}.log"] = folder / f"logs/run-{name}.log"
    dest = folder / (p + ".zip")
    require(not dest.exists(), f"保留已有交付包 {dest}，请另选目录")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        candidate = Path(tmp) / dest.name
        with ZipFile(candidate, "w", ZIP_DEFLATED) as z:
            for name, path in selected.items():
                require(path.is_file() and path.stat().st_size > 0, "缺少 " + name)
                z.write(path, p + "/" + name)
            z.write(folder / "manifest.json", p + "/experiment.json")
            z.writestr(p + "/场景说明.txt", guide(m, summary).encode("utf-8-sig"))
            z.writestr(p + "/结果/summary.json", json.dumps(summary, indent=2))
            z.writestr(p + "/结果/assertions.json", json.dumps(checks, indent=2))
            if settings["graphs"]:
                views = Path(tmp) / "views"
                render(m, tables, structure, views)
                for image in sorted(views.glob("*.svg")):
                    z.write(image, f"{p}/结构/{image.name}")
                for key in (
                    () if m["version"] == 2 else ("delay_s", "up_pct", "down_pct")
                ):
                    z.writestr(f"{p}/结果/{key}.svg", plot(m, traces, key))
        with ZipFile(candidate) as z:
            require(
                z.testzip() is None and len(set(z.namelist())) == len(z.namelist()),
                "ZIP CRC 或文件名重复",
            )
            require(
                all(f.filename.isascii() or f.flag_bits & 0x800 for f in z.infolist()),
                "ZIP 中文编码异常",
            )
            for name in source_names(m):
                z.extract(p + "/" + name, tmp)
        extracted = sources(m, Path(tmp) / p)
        replay = folder / "replay"
        if replay.exists():
            replay = Path(tempfile.mkdtemp(prefix="retry-", dir=folder)) / "replay"
        remote.run(m, replay, "replay", extracted)
        replay_tables, _ = snapshot.verify(m, replay)
        require(tables == replay_tables, "复跑原生快照发生变化")
        second, curves = analyse(m, replay)
        require(second == summary and curves == traces, "交付包复跑结果与初次仿真不同")
        candidate.rename(dest)
    write_json(
        folder / "verification.json",
        {
            "level": "L3",
            "structure": structure,
            "assertions": checks,
            "parameters": "EMA readback of saved .seq to op_runsim",
            "archive": dest.name,
            "sha256": sha256(dest.read_bytes()).hexdigest(),
            "clean_replay": replay.relative_to(folder).as_posix(),
            "replay_files": fingerprints(replay),
            "generator_diagnostics": generator_notes(folder),
            ("identical_events" if m["version"] == 2 else "identical_vectors"): True,
            "modeler_gui": "not_checked_by_cli",
            "summary": summary,
        },
    )
    return dest
