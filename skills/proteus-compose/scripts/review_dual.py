"""Replay the two real firmware images and evaluate their pin-level experiments."""

import argparse
from itertools import pairwise
import json
from math import sqrt
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proteus_compose.dual_trace import check_link, decode
from proteus_compose.injection import _read
from proteus_compose.instruments import require, read_json
from proteus_compose.motion import _at, uart
from proteus_compose.pipeline import digest
from scripts.dual_cases import cases, MS
from scripts.dual_replay import replay

AXES = (1, 2)
LINK = {"one": (1,), "both": AXES, "corrupt": (2,), "resync": (1,)}
FAULT = {
    "home_timeout": (1, 4),
    "slave_timeout": (2, 4),
    "incomplete": (2, 5),
    "conflict": (2, 5),
    "master_limit": (1, 1),
    "slave_limit": (2, 1),
    "lost": (1, 5),
    "jam": (2, 6),
    "track": (1, 8),
    "slow": (1, 7),
    "sync": (1, 7),
    "corrupt": (1, 3),
    "one": (2, 3),
    "both": (2, 3),
    "resync": (2, 3),
}


def ms(t):
    return round(t / MS, 6)


def check_build(root):
    ex = root / "examples/dual"
    hashes = dict(
        line.split()[::-1]
        for line in (root / "build/dual/compile.txt").read_text().splitlines()[3:]
    )
    require(
        set(hashes)
        == {
            "start.s",
            "control.h",
            "node.c",
            "link.sct",
            "build.ps1",
            "Master.hex",
            "Slave.hex",
        },
        "编译清单缺项",
    )
    for p, h in hashes.items():
        require(digest(ex / p) == h.lower(), f"编译输入或固件已变化 {p}")
    report = read_json(ex / "Dual.report.json")
    for p in ("Dual.pdsprj", "Master.hex", "Slave.hex"):
        require(digest(ex / p) == report["artifacts"][p], f"工程绑定不符 {p}")
    sheet, _ = _read(ex / "Dual.pdsprj")
    nets = [set(n["pins"]) for n in sheet["nets"]]
    for i in AXES:
        for tx, rx in [("PB6", "PB7"), ("PA15", "PB15")]:
            require(
                {f"U{i}.{tx}", f"U{3 - i}.{rx}"} in nets, "节点间串口或联锁未交叉连接"
            )
    for name, case in cases().items():
        require(
            case == read_json(ex / "cases" / f"{name}.json"),
            f"{name} 与实验控制变量不符",
        )
    return report["readback"]


def times(s, pin, value="1"):
    return [t for t, v in s[pin] if t > MS and v == value]


def level(s, pin, t):
    return int(_at(s[pin], t))


def position(a, t):
    homes = a["zeros"]
    return _at(a["edges"], t) - _at(homes, t)


def link(name, s, d, end, case):
    out = []
    for i, l in check_link(d).items():
        a = d[i]
        frames = a["frames"]
        gap = i in LINK.get(name, ())
        bad = name == "corrupt" and i == 2
        require(
            len(frames) > 2
            and frames[0]["ps"] < 2 * MS
            and end - frames[-1]["ps"] < 6 * MS,
            "链路记录缺首尾",
        )
        require(
            not l["truncated"]
            and not l["ackMismatches"]
            and l["ackMatched"] == len(frames) - 1,
            "应答或帧完整性异常",
        )
        require(
            l["invalid"] == (14 if bad else 0)
            and all(e["reason"] == "checksum" for e in a["errors"]),
            "坏帧不符",
        )
        require(len(l["seqGaps"]) == int(bad), "序号不连续")
        gaps = [
            (f["ps"], g["ps"])
            for f, g in pairwise(frames)
            if abs(g["ps"] - f["ps"] - 5 * MS) > MS // 10
        ]
        require(
            len(gaps) == int(gap) and all(74 * MS < y - x < 86 * MS for x, y in gaps),
            "有效帧周期异常",
        )
        if gap:
            pin = ("BAD" if bad else "MUTE") + str(i)
            require(
                gaps[0][0] < times(s, pin)[0] < times(s, pin, "0")[0] < gaps[0][1],
                "断链与干预窗口错位",
            )
        expected = "".join(
            row["serial"] for row in case["steps"] if row.get("input") == f"RX{i}"
        )
        received = bytes(b for _, b in uart(s[f"RX{i}"]))
        require(received == expected.encode(), "上位机串口指令与场景不一致")
        a["zeros"] = [[0, 0]] + [
            [t, _at(a["edges"], t)] for t in times(s, f"HOME{i}", "0")
        ]
        err = max(abs(position(a, f["ps"]) - f["pos"]) for f in frames)
        require(err <= 1, f"轴 {i} 编码器位置与上报相差 {err}°")
        for f in frames:
            t = f["ps"]
            for pin, bit in [("CLAMP", f["clamp"]), ("ALARM", f["alarm"])]:
                require(
                    level(s, pin + str(i), t) == bit, f"{pin}{i} 上报与实际引脚不符"
                )
            if f["mode"] == 5:
                require(
                    f["clamp"]
                    and f["flags"] & 6 == 2
                    and not level(s, f"CLOSED{i}", t)
                    and level(s, f"OPEN{i}", t),
                    "夹持状态未满足",
                )
        out.append(
            dict(
                frames=len(frames),
                acks=l["ackMatched"],
                bad=l["invalid"],
                maxIntervalMs=ms(l["periodMaxPs"]),
                edges=len(a["edges"]) - 1,
                maxPositionDifference=err,
                commands=expected.splitlines(),
            )
        )
    # Compare the follower's reference against the acknowledged master's actual position.
    by_seq = {}
    j = 0
    master = d[1]["frames"]
    for f in d[2]["frames"]:
        while j < len(master) and master[j]["endPs"] <= f["ps"]:
            by_seq[master[j]["seq"]] = master[j]
            j += 1
        if f["mode"] == 5:
            require(
                f["target"] == by_seq[f["ack"]]["pos"] + f["offset"],
                "从轴没有采用应答帧的实测位置",
            )
    return out


def home(s, d):
    h = [times(s, f"HOME{i}", "0") for i in AXES]
    for t, u in zip(*h):
        require(t < u, "回零顺序错误")
        for i, w in enumerate((t, u), 1):
            f = next(f for f in d[i]["frames"] if f["ps"] >= w)
            require(f["flags"] & 1 and abs(f["pos"]) <= 1, "原点未置零")
            start = max(r for r in times(s, f"REV{i}") if r < w)
            require(w - start > 30 * MS and (i == 1 or start > t), "寻零驱动先后错误")
            require(not level(s, f"REV{i}", w + 2 * MS), "原点后未及时停驱")
    require(
        not any(v for t, v in d[2]["drive"] if t < (h[0][0] if h[0] else 600 * MS)),
        "主轴未回零时从轴启动",
    )
    return [[ms(t) for t in axis] for axis in h]


def jog(d):
    for lo, hi, m, n in [
        (50, 85, 240, 0),
        (100, 125, 240, 360),
        (140, 160, -380, 360),
        (175, 185, 0, 360),
        (200, 220, 0, -240),
        (240, 310, 0, 0),
    ]:
        for i, v in enumerate((m, n), 1):
            require(
                all(_at(d[i]["drive"], t * MS) == v for t in range(lo, hi)),
                f"独立点动或方向变化串扰，轴 {i}",
            )
    for a in d.values():
        require(
            any(x[1] > y[1] for x, y in pairwise(a["edges"]))
            and max(y[1] for y in a["edges"]) > 5,
            "缺少双向反馈",
        )


def stop(name, s, d, end):
    i, fault = FAULT[name]
    require(any(f["fault"] == fault for f in d[i]["frames"]), f"未见故障 {fault}")
    trip = [times(s, f"STOP{k}")[0] for k in AXES]
    until = min(
        [end] + [t for k in AXES for t in times(s, f"STOP{k}", "0") if t > max(trip)]
    )
    require(until - max(trip) > 30 * MS, "锁定时间不足")
    halt = []
    slip = []
    quiet = []
    for k, t in enumerate(trip, 1):
        a = d[k]
        changes = [
            r
            for pin in ("REV", "FWD")
            for r in times(s, pin + str(k), "0")
            if r <= t + MS
        ]
        off = max(changes, default=0)
        halt.append(off)
        require(
            all(
                not level(s, p + str(k), t + MS)
                and not any(t + MS < r < until for r in times(s, p + str(k)))
                for p in ("REV", "FWD")
            ),
            "锁定时重新驱动",
        )
        slip.append(position(a, until) - position(a, t))
        last = max([t] + [r for r, _ in a["edges"] if t < r < until])
        require(until - last >= 30 * MS, "制动后没有连续 30 ms 的静止证据")
        quiet.append(ms(last - t))
    require(abs(trip[1] - trip[0]) <= 1.1 * MS, "双轴停机线时差过大")
    result = dict(
        reason=fault,
        tripMs=list(map(ms, trip)),
        slipDeg=slip,
        lastEdgeAfterTripMs=quiet,
    )
    if name in ("master_limit", "slave_limit", "lost") or name in LINK:
        trigger = (
            times(s, f"LIMIT{i}", "0")[0]
            if fault == 1
            else times(s, "CLOSED1")[0]
            if fault == 5
            else max(f["endPs"] for f in d[3 - i]["frames"] if f["endPs"] < trip[i - 1])
        )
        require(
            all(0 <= r - trigger < (33 if fault == 3 else 2.1) * MS for r in halt),
            "异常后停驱时间超限",
        )
        require(abs(halt[0] - halt[1]) < 1.1 * MS, "双轴停驱时差超限")
        result.update(
            triggerMs=ms(trigger),
            stopDelayMs=[ms(r - trigger) for r in halt],
            skewMs=ms(abs(halt[0] - halt[1])),
        )
    if name in LINK:
        require(29 * MS <= trip[i - 1] - trigger <= 31 * MS, "有效帧超时不符")
        for a in d.values():
            states = [f["mode"] for f in a["frames"] if f["ps"] > max(trip)]
            require(
                all(m in states for m in (6, 0, 2, 4))
                and states.index(6)
                < states.index(0)
                < states.index(2)
                < states.index(4),
                "通信恢复没有重新回零",
            )
            require(5 not in states[: states.index(4)], "恢复时旧轨迹自启")
            if name == "resync":
                require(
                    5 in states and states[-1] == 4 and abs(position(a, end) - 45) <= 1,
                    "新轨迹未同步完成",
                )
    if name == "jam":
        last = max(t for t, _ in d[2]["edges"] if t < trip[1])
        result["silentMs"] = ms(trip[1] - last)
        require(
            times(s, "BRAKE2")[0] < last and 109 * MS <= trip[1] - last < 112 * MS,
            "无运动反馈时间不符",
        )
    if name == "track":
        lag = [
            f
            for f in d[1]["frames"]
            if f["mode"] == 5 and abs(f["pos"] - f["target"]) > 45
        ]
        require(
            len(lag) >= 35 and lag[-1]["ps"] - lag[-35]["ps"] < 171 * MS,
            "未见持续规划偏差",
        )
        result["trackingErrorDeg"] = max(abs(f["pos"] - f["target"]) for f in lag)
    return result


def rms(values):
    return round(sqrt(sum(x * x for x in values) / len(values)), 3)


def metrics(d, start, stop, offset=0):
    rows = [
        (position(d[1], t * MS), position(d[2], t * MS) - offset)
        for t in range(start, stop)
    ]
    delta = [b - a for a, b in rows]
    return dict(
        windowMs=[start, stop],
        peak=max(map(abs, delta)),
        rms=rms(delta),
        mean=round(sum(delta) / len(delta), 3),
    )


def trajectory(name, s, d, end):
    offset = 12 if name == "offset" else 0
    master = [f for f in d[1]["frames"] if f["mode"] == 5]
    targets = [f["target"] for f in master]
    require(max(targets) == 90 and min(targets) == -60, "轨迹端点不符")
    turn = targets.index(90)
    reverse = next(j for j in range(turn + 1, len(targets)) if targets[j] < 90)
    for j in range(len(targets) - 1):
        require(
            0 <= (targets[j + 1] - targets[j]) * (1 if j < turn else -1) <= 2,
            "轨迹顺序或步长异常",
        )
    # Integer positions over 100 ms remove the 5 ms frame quantization.
    up = max(b - a for a, b in zip(targets, targets[20:])) * 10
    down = max(a - b for a, b in zip(targets, targets[20:])) * 10
    require((up, down) == (300, 240), "分段规划速度不符")
    reverse_ms = int(master[reverse]["ps"] // MS)
    for i, a in d.items():
        require(
            all(
                f["offset"] == offset
                and f["flags"] & 24 == (0 if name == "base" else 8)
                for f in a["frames"]
                if f["mode"] == 5
            ),
            "偏差或前馈配置错误",
        )
        require(
            any(
                f["flags"] & 32 and abs(f["pos"] - 90 - (i - 1) * offset) <= 1
                for f in a["frames"]
                if f["mode"] == 5
            ),
            "第一段未停稳",
        )
        f = a["frames"][-1]
        require(
            f["mode"] == 4
            and f["flags"] & 38 == 36
            and not f["clamp"]
            and abs(position(a, end) + 60 - (i - 1) * offset) <= 1,
            "未停稳释放或目标位置错误",
        )
        opened = times(s, f"CLAMP{i}", "0")[0]
        require(
            opened - a["edges"][-1][0] >= 30 * MS
            and not any(v for t, v in a["drive"] if t >= opened - 30 * MS),
            "未停稳就松开",
        )
        require(
            times(s, f"CLAMP{i}")[0] < times(s, f"CLOSED{i}", "0")[0] < master[0]["ps"]
            and opened < times(s, f"OPEN{i}", "0")[0],
            "夹持流程缺失",
        )
    final = [position(a, end) for a in d.values()]
    require(abs(final[1] - final[0] - offset) <= 1, "稳态同步误差超限")
    path = [position(d[2], t * MS) - offset for t in range(410, int(end / MS))]
    return dict(
        speed=[up, -down],
        final=final,
        offset=offset,
        forwardOvershoot=max(0, max(path) - 90),
        reverseOvershoot=max(0, -60 - min(path)),
        accelerating=metrics(d, 410, 510, offset),
        cruising=metrics(d, 510, 710, offset),
        reversing=metrics(d, reverse_ms - 10, reverse_ms + 90, offset),
        overall=metrics(d, 410, 1800, offset),
    )


def coupling(name, s, d):
    report = metrics(d, 420, 1135)
    # Common master reference. Sample the actual AB channels at each telegram.
    frames = [f for f in d[1]["frames"] if 420 * MS <= f["ps"] < 1135 * MS]
    report["trackingRms"] = []
    report["meanDuty"] = []
    report["maxDuty"] = []
    for i, a in d.items():
        require(
            all(
                f["flags"] & 24 == (24 if name == "cross" else 8)
                for f in a["frames"]
                if f["mode"] == 5
            ),
            "耦合开关或前馈不符",
        )
        report["trackingRms"].append(
            rms([position(a, f["ps"]) - f["target"] for f in frames])
        )
        duty = [_at(a["drive"], t * MS) for t in range(590, 650)]
        report["meanDuty"].append(round(sum(duty) / len(duty), 3))
        # 999 us measured carrier, 950 us maximum high; 951 per mille after rounding.
        peak = max(abs(v) for t, v in a["drive"] if 420 * MS < t < 1134 * MS)
        require(peak <= 951, "正常驱动限幅异常")
        report["maxDuty"].append(peak)
    require(
        [round(ms(t)) for t in times(s, "DRAG2") + times(s, "DRAG2", "0")]
        == [545, 735],
        "负载窗口不符",
    )
    return report


def slowdown(name, s, d, end):
    r = metrics(d, 420, int(end / MS))
    edges = sorted({t for a in d.values() for t, v in a["edges"] if t >= 420 * MS})
    over = next(
        (t for t in edges if abs(position(d[2], t) - position(d[1], t)) > 38), None
    )
    alarm = [times(s, f"ALARM{i}") for i in AXES]
    if name == "brief":
        require(
            over is None
            and not any(alarm)
            and not any(f["flags"] & 64 for a in d.values() for f in a["frames"]),
            "短扰动误报警",
        )
        return r
    require(over is not None and all(alarm), "未观测到超限和报警")
    r.update(
        firstOverMs=ms(over),
        alarmMs=[ms(t[0]) for t in alarm],
        slowFrameMs=[],
        localErrorDeg=[],
    )
    for i, a in d.items():
        # At an alarm the remote encoder is only known up to the last complete frame.
        def local_error(t):
            peer = next(f for f in reversed(d[3 - i]["frames"]) if f["endPs"] <= t)
            return (position(a, t) - peer["pos"]) * (1 if i == 2 else -1)

        error = local_error(alarm[i - 1][0])
        require(abs(error) > 38, "报警时本端误差未超限")
        r["localErrorDeg"].append(error)
        if name == "recover":
            clear = times(s, f"ALARM{i}", "0")
            require(
                len(clear) == 1
                and clear[0] > alarm[i - 1][0]
                and abs(local_error(clear[0])) <= 22,
                "报警清除不符合回差",
            )
        slow = [f for f in a["frames"] if f["flags"] & 64]
        require(slow and 0 <= slow[0]["ps"] - alarm[0][0] < 7 * MS, "双轴未降速")
        r["slowFrameMs"].append(ms(slow[0]["ps"]))
        u = [abs(v) for t, v in a["drive"] if 845 * MS <= t < 975 * MS]
        require(u and 0 < max(u) <= 231, "报警期间 PWM 未限幅")
    r["speedDegS"] = [
        [10 * (position(a, b * MS) - position(a, (b - 100) * MS)) for a in d.values()]
        for b in (540, 980)
    ]
    require(
        all(before > after for before, after in zip(*r["speedDegS"])), "实际速度未下降"
    )
    if name == "recover":
        r["clearMs"] = [ms(times(s, f"ALARM{i}", "0")[0]) for i in AXES]
        require(
            all(
                a["frames"][-1]["mode"] == 5 and not a["frames"][-1]["flags"] & 64
                for a in d.values()
            )
            and abs(position(d[2], end) - position(d[1], end)) <= 22,
            "瞬态报警没有恢复",
        )
    return r


def evaluate(name, s, end, case):
    d = decode(s, end_ps=end)
    result = dict(durationMs=ms(end), nodes=link(name, s, d, end, case))
    if name == "jog":
        jog(d)
    else:
        result["homeMs"] = home(s, d)
    if name in FAULT:
        result["stop"] = stop(name, s, d, end)
    else:
        require(
            not any(
                times(s, f"STOP{i}") or any(f["fault"] for f in d[i]["frames"])
                for i in AXES
            ),
            "正常运行时锁定",
        )
    if name in ("home_timeout", "slave_timeout", "conflict", "incomplete", "invalid"):
        require(
            all(f["mode"] != 5 for a in d.values() for f in a["frames"]),
            "禁止运动时进入同步",
        )
        if name in ("incomplete", "invalid", "conflict"):
            require(
                not any(v for a in d.values() for t, v in a["drive"] if t >= 200 * MS),
                "条件不满足时启动",
            )
    if name in ("base", "feed", "offset"):
        result["trajectory"] = trajectory(name, s, d, end)
    if name in ("load", "cross"):
        result["coupling"] = coupling(name, s, d)
    if name in ("slow", "sync", "recover", "brief"):
        result["response"] = slowdown(name, s, d, end)
    return result


def review(root=ROOT):
    board = check_build(root)
    results = {}
    for name, case in cases().items():
        try:
            results[name] = evaluate(name, *replay(root, name), case)
        except (ValueError, KeyError, IndexError, StopIteration) as exc:
            raise ValueError(f"{name} 验收失败，{exc or '缺少必要事件'}") from exc
    for phase in ("accelerating", "cruising", "reversing", "overall"):
        require(
            results["feed"]["trajectory"][phase]["rms"]
            < results["base"]["trajectory"][phase]["rms"],
            f"{phase} 前馈未减小误差",
        )
    off, on = (results[k]["coupling"] for k in ("load", "cross"))
    require(
        on["peak"] < off["peak"]
        and on["rms"] < off["rms"]
        and on["meanDuty"][0] < off["meanDuty"][0]
        and on["meanDuty"][1] > off["meanDuty"][1],
        "耦合方向或效果不符",
    )
    return dict(board=board, cases=results)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-o", type=Path)
    dest = ap.parse_args().o
    data = review()
    if dest:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("x", encoding="utf-8", newline="\n") as out:
            json.dump(data, out, ensure_ascii=False, indent=2)
            out.write("\n")
    print(f"{len(data['cases'])} 项双轴原生场景通过")
