"""Replay the independent demo, including deliberately broken builds and input cases."""

import argparse
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from proteus_compose.injection import _read
from proteus_compose.instruments import read_json, require
from proteus_compose.motion import _at
from proteus_compose.net_targets import check_sdf
from proteus_compose.pipeline import digest
from scripts import (
    demo_build,
    demo_cases,
    demo_diagnose,
    demo_layout,
    demo_oled,
    demo_rtos,
)
from scripts.dual_replay import _replay

DATA = ROOT / "build/demo"
EX = ROOT / "examples/demo"
HEX = ("Master.hex", "Slave.hex")
MS = 10**9
RUNS = {
    "display": "display",
    "resistor": "display",
    "copy": "display",
    "full": "display",
    "startup": "boot",
    "div": "boot",
    "quiet": "boot",
    "slow": "boot",
    "load": "load",
    "normal": "load",
    "stress": "load",
    "overlay": "overlay",
    "limit": "limit",
    "held": "held",
    "typing": "typing",
    "sequence": "sequence",
}


def replay(name):
    case = RUNS[name]
    scene = EX / "cases" / f"{case}.json"
    require(read_json(scene) == demo_cases.experiment(case), f"{case} 输入与生成器不符")
    shots = [
        row["screenshot"] for row in read_json(scene)["steps"] if "screenshot" in row
    ]
    board = EX / {"sequence": "view", "resistor": "resistor"}.get(name, "fixture")
    build = "stress" if name == "overlay" else name
    firmware = (
        DATA / "builds" / build
        if build in ("startup", "copy", "full", "quiet", "div", "normal", "stress")
        else EX / "standalone"
    )
    with TemporaryDirectory() as work:
        project = Path(work) / "Demo.pdsprj"
        shutil.copyfile(board / project.name, project)
        for f in HEX:
            shutil.copyfile(firmware / f, project.parent / f)
        return _replay(project, scene, DATA / name, HEX, screenshots=shots)


def stable(s, pin, v, start, end):
    require(
        end > start
        and _at(s[pin], start) == v
        and all(val == v for t, val in s[pin] if start < t < end),
        f"{pin} 在 {start / MS:.3f}–{end / MS:.3f} ms 未保持 {v}",
    )


def edge(s, pin, level, start):
    t = next((t for t, v in s[pin] if v == level and t >= start), None)
    require(t is not None, f"{pin} 缺少到 {level} 的跳变")
    return t


def sequence(s, end):
    rx, _ = demo_rtos.serial(s, "RX1", end)
    require(rx == "G\ru\rO\rH\r", "G/U/O/H 命令不符")
    data = demo_oled.review(s)
    require(
        not data["errors"]
        and data["matched"] == len(data["snapshots"]) == 18
        and data["ack"] == data["bytes"] == 1564,
        "OLED/串口快照不一致",
    )
    home1, home2, co, cc, limit = [
        edge(s, key, "0", MS)
        for key in ("HOME1", "HOME2", "CLOSED1", "CLOSED2", "LIMIT2")
    ]
    require(home1 < home2 < co < cc < limit, "原点、夹持和限位输入顺序不符")
    off = []
    for axis, home in zip("12", (home1, home2)):
        start = edge(s, "REV" + axis, "1", MS)
        halt = edge(s, "REV" + axis, "0", start)
        require(start < home and 10 * MS <= halt - home <= 14 * MS, "寻零/防抖时序")
        if axis == "1":
            first = halt
        else:
            require(first < start, "主轴未回零从轴已动")
        for direction in ["FWD", "REV"]:
            stable(s, direction + axis, "0", halt, cc)
            require(edge(s, direction + axis, "1", cc) < limit, "缺少正反转")
        trip = edge(s, "STOP" + axis, "1", limit)
        require(0 < trip - limit < 3 * MS, "限位联停延迟")
        for direction in ["FWD", "REV"]:
            stable(s, direction + axis, "0", trip + MS, 3300 * MS)
        stable(s, "CLAMP" + axis, "1", co, 2950 * MS)
        stable(s, "CLAMP" + axis, "0", 3000 * MS, end)
        off.append((trip - limit) / MS)
    require(edge(s, "REV1", "1", 3300 * MS) < end, "未重新寻零")
    return dict(
        matches=data["matched"],
        ack=data["ack"],
        singleMs=(cc - co) / MS,
        limitMs=limit / MS,
        tripDelayMs=off,
    )


def typing(s, end):
    text, times = demo_rtos.serial(s, "RX1", end)
    console, _ = demo_rtos.serial(s, "CONSOLE1", end)
    require(
        text == "g\r\nG\no\rM9" and times[1] - times[0] == 420 * MS,
        "慢输入/换行/残帧不符",
    )
    marks = re.findall(r"([A-Z]#\+\d{5})", console)
    require(
        [m for i, m in enumerate(marks) if not i or marks[i - 1] != m]
        == ["G#+00001", "G#+00002", "O#+00003"]
        and "F23" in console,
        "重复命令、误执行残帧或缺少通信故障",
    )
    start = edge(s, "MUTE1", "1", MS)
    require(start > times[-1], "断链前没有残帧")
    for axis in "12":
        stop = edge(s, "STOP" + axis, "1", start)
        require(28 * MS < stop - start < 33 * MS, "串口残帧影响保护时间")
        stable(s, "STOP" + axis, "1", stop, end)
    return dict(bytes=repr(text), accepted=3, delayMs=420)


def startup(name, s, end):
    expected = "GRIP CC F00|OPEN BOTH" if name == "held" else "GRIP OO F21|CHECK K6"
    require(demo_rtos.serial(s, "CONSOLE1", end)[0].count(expected) >= 2, "未提示释放")
    if name == "held":
        for i in "12":
            stable(s, "OPEN" + i, "1", MS, end)
            stable(s, "CLOSED" + i, "0", MS, end)
    else:
        stable(s, "LIMIT2", "0", MS, end)
    for i in "12":
        for pin in ("FWD", "REV", "CLAMP"):
            stable(s, pin + i, "0", MS, end)
    return expected


def builds():
    for name in ("cube", "clean"):
        result = demo_build.review(DATA / "builds" / name)
        require(
            result["cubemx"] == (name == "cube"),
            "两次清洁重建应分别覆盖 CubeMX 与直接编译",
        )
        for label in ("standalone", "alternate", "fixture", "resistor", "view"):
            demo_build.check_binding(EX / label / "Demo.pdsprj", result["targets"])
    for mode in ["normal", "stress"]:
        folder = DATA / "builds" / mode
        log = read_json(folder / "build.json")
        require(
            log["mode"] == mode
            and log["simulationPort"] == digest(folder / "port.c")
            and log["images"] == {f: digest(folder / f) for f in HEX},
            "RTOS 构建错配",
        )
        for source, sha in log["sources"].items():
            require(
                (
                    source.startswith("examples/demo/")
                    or source == "scripts/demo_rtos.py"
                )
                and ".." not in Path(source).parts
                and digest(ROOT / source) == sha,
                f"RTOS 输入变化 {source}",
            )
    layouts = demo_layout.review(
        EX / "standalone/Demo.pdsprj", EX / "alternate/Demo.pdsprj"
    )
    require(layouts["sameFirmware"], "两布局 HEX 不同")
    return layouts["comparison"]


def experiments():
    results = {}
    oled = {}
    tasks = []
    for name in RUNS:
        signals, end = replay(name)
        if name in ("display", "resistor", "full"):
            data = demo_oled.review(signals)
            require(
                not data["errors"]
                and data["matched"] == 11
                and data["bytes"] == data["ack"]
                and data["tailClears"]
                and data["signChanges"],
                f"{name} 屏幕回读异常",
            )
            oled[name] = data
        if name in ("limit", "held"):
            results[name] = startup(name, signals, end)
        if name == "sequence":
            results[name] = sequence(signals, end)
        if name == "typing":
            results[name] = typing(signals, end)
        if name in ("load", "normal", "stress", "overlay"):
            measurement = demo_rtos.analyze(
                signals, end, {"load": "bare", "overlay": "stress"}.get(name, name)
            )
            if name == "overlay":
                require(
                    measurement["oled"]["stopWindowWrites"] > 0, "未覆盖断链期间写屏"
                )
                results["overlay"] = measurement
            else:
                tasks.append(measurement)
    results["rtos"] = demo_rtos.compare(tasks)
    results["oled"] = {
        n: demo_oled.compare(oled["display"], oled[n]) for n in ("resistor", "full")
    }
    results["diagnosis"] = demo_diagnose.audit(DATA)["comparison"]
    for name, expected in [("slow", "slow"), ("stall", "stalled")]:
        r = demo_diagnose.review(DATA / name)
        require(
            r["status"] == expected
            and (
                name != "stall"
                or (r["timedOut"] and r["screenshot"] and r["interrupted"])
            ),
            f"{name} 时间判据不符",
        )
        results[name] = r["clock"]
    return results


STATES = {
    "master": "PRESS K1 MASTER",
    "slave": "PRESS K5 SLAVE",
    "zero": "SEND G OR C",
    "close": r"CLOSE BOTH.G.\+00001",
    "single": "GRIP CO F00.CLOSE BOTH",
    "positive": r"M\+00\d[1-9]\d S\+\d+.*GRIP CC F00.G ENDS LOOP",
    "negative": r"M-00\d[1-9]\d S-\d+.*GRIP CC F00.G ENDS LOOP",
    "limit": "GRIP CC F21",
    "stopped": "GRIP CC F21.SEND U",
}
RECOVERY = {
    "unlock": r"SEND H OR G.U.\+00002",
    "release": r"O.\+00003",
    "opened": r"GRIP OO F00.SEND H OR G.O.\+00003",
    "again": r"PRESS K1 MASTER.H.\+00004",
    "second-slave": "PRESS K5 SLAVE",
    "second-zero": "SEND G OR C",
    "second-close": r"CLOSE BOTH.G.\+00005",
    "second-motion": STATES["positive"],
    "restart": "GRIP CC F00.OPEN BOTH",
    "reopen": "GRIP OO F00.PRESS K1 MASTER",
}


def desktop(label, pixels=False):
    folder = DATA / label
    project = EX / label / "Demo.pdsprj"
    a = label == "standalone"
    receipt = read_json(folder / "desktop.json")
    require(
        receipt["files"]
        == {f: digest(project.parent / f) for f in (project.name, *HEX)},
        "桌面工程或双 HEX 不符",
    )
    check_sdf(folder / "Demo.SDF", project.name, _read(project)[0])
    rows = receipt["events"]
    require(all(r["ms"] <= n["ms"] for r, n in zip(rows, rows[1:])), "桌面事件逆序")
    controls = [
        (r["name"], r.get("control", r.get("letter")))
        for r in rows
        if r["name"] in ("press", "keyboard", "paste")
    ]
    expected = [
        ("press", "K1"),
        ("press", "K5"),
        ("paste", "G") if a else ("keyboard", "g"),
        ("press", "SW1"),
        ("press", "SW2"),
        ("press", "K6"),
    ]
    states = STATES.copy()
    if a:
        states.update(RECOVERY)
        expected.extend(
            [
                ("keyboard", "u"),
                ("keyboard", "o"),
                ("press", "SW1"),
                ("press", "SW2"),
                ("keyboard", "h"),
                ("press", "K1"),
                ("press", "K5"),
                ("keyboard", "g"),
                ("press", "SW1"),
                ("press", "SW2"),
            ]
        )
        reopen = next(r for r in rows if r["name"] == "reopen-window")
        # The original capture stored the final PID in the header. Both window sets are retained.
        first = next(r for r in rows if r["name"] == "windows")
        require(
            first["ms"] < reopen["ms"]
            and first["windows"].keys().isdisjoint(reopen["windows"])
            and all(
                any("Proteus 8" in title for title, _ in event["windows"].values())
                and any(
                    title == "Virtual Terminal"
                    for title, _ in event["windows"].values()
                )
                for event in (first, reopen)
            ),
            "关闭重开缺少独立窗口",
        )
        require(
            [r["source"] for r in rows if r["name"] == "scope"]
            == [digest(DATA / "scope.png")],
            "波形图来源不符",
        )
    require(controls == expected, "桌面操作顺序不符")
    matched = {}
    for i, r in enumerate(rows):
        name = r["name"]
        if "sha256" in r:
            require(
                Path(name).name == name
                and digest(folder / (name + ".png")) == r["sha256"],
                f"{name} 原图不符",
            )
        if name in states:
            m = rows[i - 1]
            require(
                "sha256" in r
                and m["name"] == "match"
                and re.search(states[name], m["row"])
                and name not in matched,
                f"{name} 终端回报不符",
            )
            matched[name] = m["row"]
            if pixels:
                from PIL import Image
                from proteus_compose.native import terminal_text

                with Image.open(folder / (name + ".png")) as im:
                    lines = terminal_text(im.crop((78, 169, 528, 419))).splitlines()
                require(
                    any(re.search(states[name], line) for line in lines),
                    f"{name} 图像与终端不符",
                )
    require(list(matched) == list(states), "缺少桌面状态或状态逆序")
    return matched


def review(pixels=False):
    result = dict(
        layout=builds(),
        desktop={k: desktop(k, pixels) for k in ("standalone", "alternate")},
        runs=experiments(),
    )
    if pixels:
        from scripts.demo_pixels import audit

        check = audit(DATA / "sequence")
        require(check["matched"] == 12 and not check["errors"], "12 步 OLED 点阵不符")
        result["pixels"] = check
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pixels", action="store_true")
    p.add_argument("-o", "--out", type=Path)
    a = p.parse_args()
    result = review(a.pixels)
    if a.out:
        with a.out.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    print(
        "通过两套独立布局、双目标重建、16 组波形和停滞对照。"
        + ("已复核终端及 OLED 点阵。" if a.pixels else "未启用图像复核。")
    )
