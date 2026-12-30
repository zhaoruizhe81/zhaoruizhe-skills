"""离线复判关节预警、制动与紧急保存，按假设电源参数扫描保持余量。"""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proteus_compose import motion
from proteus_compose.digital_wave import read_vcd
from proteus_compose.instruments import read_json, require
from proteus_compose.joint_memory import _STATUS
from proteus_compose.pipeline import EvidenceMissing, digest
from proteus_compose.power_loss import MS, budget, cutoff_sweep, review
from scripts import review_joint as joint

FAST = {"forward": 900, "reverse": -900}
ARCHIVE = {"save1": ("save1/capture", 2600), "cycle1": ("cycle1/cycle", 925)}
DEFAULT_MODEL = {
    "capacitance_uf": 2200,
    "current_ma": 50,
    "esr_mohm": 100,
    "warning_mv": 3300,
    "minimum_mv": 2800,
    "write_cycle_ps": 10 * MS,
    "dispatch_ps": 6 * MS,
}


def _input(target, queries):
    events = [(10 + i, i, 1) for i in range(4)]
    events.extend(
        [(120 * MS, 1, 0), (160 * MS, 1, 1), (685 * MS, 4, 0), (855 * MS, 4, 2)]
    )
    for ms, msg in [(325, f"{target}\r"), *((q, "Q") for q in queries)]:
        for i, byte in enumerate(msg.encode("ascii")):
            for j, bit in enumerate("0" + f"{byte:08b}"[::-1] + "1"):
                events.append((ms * MS + (10 * i + j) * 10**12 // 9600, 0, int(bit)))
    return sorted(events)


def _fast_checks(s, events, target, queries, result):
    for i, name in enumerate(("RX", "HOME", "MIN", "MAX")):
        expected = [[0, "z" if not i else "1"]]
        for t, channel, v in events:
            if channel == i and str(v) != expected[-1][1]:
                expected.append([t + (700 if i else 0), str(v)])
        require(s[name] == expected, f"{name} 波形与输入不符")
    require(
        bytes(b for _, b in motion.uart(s["RX"]))
        == f"{target}\r".encode() + b"Q" * len(queries),
        "RX 给定与查询不符",
    )
    sign = 1 if target > 0 else -1
    direction = "FWD" if sign > 0 else "REV"
    pins = {k: motion._binary(s[k], k) for k in ("FWD", "REV", "PWM", "ALARM")}
    warning = result["warningPs"]
    opposite = "REV" if sign > 0 else "FWD"
    require(
        motion._at(pins[direction], warning)
        and not motion._at(pins[opposite], warning)
        and not result["alreadyBraked"]
        and result["delayPs"]["brake"] <= 2 * MS
        and result["saveSpeed"]["dps"] is not None
        and sign * result["saveSpeed"]["dps"] > 0
        and sign * result["brakeDelta"] > 0
        and sign * result["finalMinusSaved"] > 0,
        "高速预警的驱动方向、制动或 AB 漂移不符",
    )
    pos = [(t, x - result["zeroRaw"]) for t, x in motion.quadrature(s["A"], s["B"])]
    writes = result["emergency"]["writes"]
    require(
        len(writes) == 3
        and 499 * MS <= writes[1]["startPs"] <= 506 * MS
        and motion._at(pos, writes[1]["startPs"]) == writes[1]["position"]
        and result["positions"]["writeStart"] == result["savedPosition"],
        "定时保存或紧急保存与 AB 不符",
    )
    pulses, delta = motion._drive(pins, pos, 340 * MS, warning, sign)
    tx = list(motion._lines(s["TX"]))
    require(
        len(tx) == 6 + len(queries)
        and tx[2][1] == "HOME ZERO SAVED"
        and writes[0]["endPs"] < tx[2][0] < 325 * MS
        and tx[4][1] == result["tx"]["text"]
        and result["tx"]["lock"]["target"] == target
        and result["eventPs"]["confirm"] < 855 * MS,
        "高速预警确认或 LOCK 目标不符",
    )
    replies = []
    ready = list(motion._requests(s["RX"]))
    for (rx, command), (t, text) in zip(ready, [tx[3], *tx[6:]]):
        match = _STATUS.fullmatch(text)
        require(
            match and rx < t and match[1] == ("LOCK" if command == "Q" else "RUN"),
            "状态应答错误",
        )
        q = motion._query(match, rx, t, pos)
        require(
            q["target"] == target
            and 2300 <= q["adc"] <= 4095
            and (not q["pwm"] if command == "Q" else t < warning),
            "给定、ADC 或恢复后锁定不符",
        )
        replies.append(q)
    require(
        result["settled"]
        and replies[-1]["pos"] == result["settledPosition"]
        and result["lastAbPs"] + 100 * MS <= replies[-1]["rxPs"],
        "末次 Q 未确认 100 ms 制动静止位置",
    )
    require(
        [v for _, v in pins["ALARM"]] == [0, 1]
        and result["eventPs"]["readback"] < pins["ALARM"][-1][0] < 855 * MS,
        "ALARM 锁存不符",
    )
    return {
        "target": target,
        "pulses": pulses,
        "delta": delta,
        "replies": replies,
        "alarmPs": pins["ALARM"][-1][0],
    }


def replay_fast(folder, target):
    """验证 save 激励副本、回调、固件及输入序列。所有重建产物仅存于临时目录。"""
    bench = joint.bench
    end_ms, queries = 2000, (890, 1760)
    source = joint.DATA / "j1/out/Servo.pdsprj"
    capture, project = folder / "capture", folder / "bench/Servo.pdsprj"
    record = read_json(folder / "bench.json")
    events = _input(target, queries)
    expected = "".join(f"{t} {ch} {v}\n" for t, ch, v in events).encode("ascii")
    require(
        (folder / "input.txt").read_bytes() == expected
        and read_json(folder / "wave.json")
        == dict(bench.plan("save"), endPs=end_ms * MS),
        "高速试验输入或计划不符",
    )
    require(
        record["scene"] == "save"
        and record["driver"] == bench.DRIVER_SHA == digest(bench.DRIVER)
        and record["input"] == digest(folder / "input.txt")
        and record["source"] == digest(source)
        and record["report"] == digest(capture / "wave.report.json")
        and digest(joint.wave.MODEL) == joint.wave.MODEL_SHA256,
        "高速试验采集绑定不符",
    )
    firmware = digest(joint.DATA / "binaries/original/Joint.hex")
    for path in (source.parent, project.parent, capture):
        require(digest(path / "Joint.hex") == firmware, f"{path} 固件不符")
    with TemporaryDirectory() as work:
        # save 与高速试验共用同一激励模型和接线，时刻、给定仅在外部 input.txt 中。
        rebuilt = bench.prepare(source, Path(work) / "stim", "save")
        require(
            joint.injection._read(rebuilt)[1] == joint.injection._read(project)[1],
            "激励工程不符",
        )
        s = joint.replay(project, folder / "wave.json", capture, Path(work) / "wave")
    result = review(s, 685 * MS, end_ps=end_ms * MS)
    checks = _fast_checks(s, events, target, queries, result)
    result.update(
        fast=checks,
        evidence={
            "source": "rawReplay",
            "input": record["input"],
            "report": record["report"],
            "firmware": firmware,
            "vcd": digest(capture / "wave.vcd"),
        },
    )
    return result


def review_vcd(path, warning_ps):
    signals, _, end = read_vcd(path.read_text(encoding="utf-8"))
    result = review(signals, warning_ps, end_ps=end)
    result["evidence"] = {"source": "vcd", "vcd": digest(path)}
    return result


def run(extra=(), *, model=None, cuts_ps=()):
    cases = {
        k: review_vcd(joint.DATA / p / "wave.vcd", t * MS)
        for k, (p, t) in ARCHIVE.items()
    }
    save, cycle = cases["save1"], cases["cycle1"]
    require(
        save["alreadyBraked"]
        and save["saveSpeed"]["state"] == "quiet"
        and save["settledPosition"] == save["savedPosition"]
        and not save["brakeEdges"],
        "save1 未复现静止保存",
    )
    require(
        not cycle["alreadyBraked"]
        and cycle["saveSpeed"]["state"] == "moving"
        and cycle["settled"]
        and cycle["finalMinusSaved"] > 0,
        "cycle1 未复现运动中保存和正向漂移",
    )
    for name, target in FAST.items():
        cases[name] = replay_fast(ROOT / "build/run" / name, target)
    for name, path, warning_ps in extra:
        require(name and name not in cases, f"重复或空试验名 {name}")
        cases[name] = review_vcd(Path(path), int(warning_ps))
    for result in cases.values():
        result["budget"] = budget(result, **(DEFAULT_MODEL if model is None else model))
        times = result["delayPs"]
        cuts = {
            t + offset
            for t in times.values()
            for offset in (-1, 0, 1)
            if t + offset >= 0
        }
        result["cuts"] = cutoff_sweep(result, sorted(cuts.union(cuts_ps)))
    return {
        "status": "pass",
        "physicalPowerLoss": "untested",
        "interruptedPage": "untested",
        "cases": cases,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case",
        action="append",
        nargs=3,
        default=[],
        metavar=("NAME", "VCD", "WARNING_PS"),
    )
    parser.add_argument(
        "--cut-ps",
        type=int,
        action="append",
        default=[],
        help="追加相对预警的电源截止点",
    )
    for key, default in DEFAULT_MODEL.items():
        parser.add_argument(
            "--" + key.replace("_", "-"),
            type=int,
            default=default,
            help=f"假设值，默认 {default}",
        )
    parser.add_argument("-o", type=Path, help="新建完整 JSON 报告")
    args = parser.parse_args(argv)
    try:
        result = run(
            args.case,
            model={k: vars(args)[k] for k in DEFAULT_MODEL},
            cuts_ps=args.cut_ps,
        )
        if args.o:
            args.o.parent.mkdir(parents=True, exist_ok=True)
            with args.o.open("x", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
        for name, r in result["cases"].items():
            b = r["budget"]
            result["cases"][name] = {
                "savedPosition": r["savedPosition"],
                "finalPosition": r["finalPosition"],
                "settled": r["settled"],
                "finalMinusSaved": r["finalMinusSaved"],
                "saveDps": r["saveSpeed"]["dps"],
                "delayPs": r["delayPs"],
                "assumedHoldPs": b["holdPs"],
                "observedCut": b["observedCut"],
                "modeledWorst": b["worst"],
                "pollWithinTimeout": b["pollWithinTimeout"],
                "requestedCuts": cutoff_sweep(r, args.cut_ps),
            }
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        EvidenceMissing,
    ) as exc:
        print(f"预警复判失败 {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
