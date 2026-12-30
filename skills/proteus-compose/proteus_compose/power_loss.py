"""关节预警复判和恒流保持预算。波形时刻及相对延时均为整数 ps。"""

from . import motion
from .joint_memory import _STATUS
from .serial_memory import decode_i2c, review_memory

MS = 10**9
QUIET = 100 * MS


def _confirmation(rows, after, end, position):
    frames = motion.uart(rows)
    text = bytes(b for _, b in frames)
    success = b"LOW VOLT SAVED\r\n"
    if text.count(b"LOW VOLT") != 1 or success not in text:
        raise ValueError("缺少唯一 LOW VOLT SAVED 确认")
    i = text.index(success)
    start, lf = frames[i][0], frames[i + len(success) - 1][0]
    if start <= after or (i and frames[i - 1][0] >= after):
        raise ValueError("TX 保存确认早于回读或消息错误")
    # 最后一个 LF 的边沿位于 0、2、3、4、5、9 位。字节间有空闲，不能用串长乘帧长。
    edges = motion._between(rows, lf, end)[:5]
    if len(edges) != 5:
        raise ValueError("TX 换行符截断")
    bit = edges[1][0] - edges[0][0]
    complete = lf + bit * 10
    if (
        [t - lf for t, _ in edges] != [n * bit for n in (2, 3, 4, 5, 9)]
        or complete > end
        or motion._between(rows, edges[-1][0], complete - 1)
    ):
        raise ValueError("TX 换行符时序或停止位错误")
    j = i + len(success)
    line = text[j:].partition(b"\r\n")
    match = _STATUS.fullmatch(line[0].decode("ascii"))
    if not line[1] or not match or match[1] != "LOCK":
        raise ValueError("缺少紧随保存的 LOCK 状态")
    lock = motion._query(match, start, frames[j][0], position)
    lock.pop("rxPs")  # 此次为固件主动报告，没有对应的查询命令。
    if lock["pwm"] or not 0 <= lock["adc"] < 2300:
        raise ValueError("LOCK 应为零 PWM 和低 ADC")
    return {
        "text": success.decode("ascii").strip(),
        "startPs": start,
        "lfPs": lf,
        "bitPs": bit,
        "completePs": complete,
        "lock": lock,
    }


def _memory(signals, zero, warning):
    memory = review_memory(signals)
    if memory["errors"]:
        raise ValueError("，".join(memory["errors"]))
    writes = memory["writes"]
    if (
        len(memory["boots"]) != 1
        or len(writes) < 2
        or writes[0]["position"] != 0
        or not zero <= writes[0]["startPs"] < writes[0]["endPs"] < warning
    ):
        raise ValueError("缺少启动读取或 HOME 零位保存")
    w = writes[-1]
    if (
        not warning <= w["startPs"]
        or w["clear"]
        or not w["verified"]
        or len(w["polls"]) < 2
        or w["readyPs"] - w["stopPs"] >= 13 * MS
    ):
        raise ValueError("缺少预警后紧急页写、忙 NACK、就绪 ACK 或有效回读")
    # readyPs 是轮询 STOP。另取实际成功轮询的第九个 SCL 上升沿。
    frames = decode_i2c(signals["SCL"], signals["SDA"])
    poll, pointer = frames[-3:-1]
    clock = motion._binary(signals["SCL"], "SCL")
    ack = [t for t, v in motion._between(clock, poll["startPs"], poll["endPs"]) if v][8]
    maxima = {
        "pagePs": max(r["stopPs"] - r["startPs"] for r in writes),
        "pollPs": max(
            f["endPs"] - frames[i - 1]["endPs"]
            for i, f in enumerate(frames)
            if f["bytes"] == [0xA0]
        ),
        "readPs": max(r["endPs"] - r["readyPs"] for r in writes),
        "busyPs": max(r["readyPs"] - r["stopPs"] for r in writes),
    }
    return dict(
        **w,
        writeCount=len(writes),
        nackCount=len(w["polls"]) - 1,
        lastNackStopPs=frames[-4]["endPs"],
        ackPs=ack,
        readStartPs=pointer["startPs"],
        priorBusyPs=max(0, writes[-2]["endPs"] - warning),
        maxima=maxima,
        writes=[
            {k: row[k] for k in ("startPs", "endPs", "slot", "seq", "position")}
            for row in writes
        ],
    )


def _speed(position, t):
    # 1 边沿 = 1°。没有近期边沿时不外推上一次运动的速度。
    recent = motion._between(position, t - QUIET, t)
    step = motion._at(position, t) - motion._at(position, t - 10 * MS)
    result = {
        "atPs": t,
        "edges100ms": len(recent),
        "mean10msDps": step * 100,
        "edgeIntervalPs": None,
        "lastEdgeAgePs": t - motion._last(position, t)[0],
        "state": "moving" if recent else "quiet",
        "dps": None if recent else 0,
    }
    if len(recent) >= 2:
        (a, x), (b, y) = recent[-2:]
        result.update(edgeIntervalPs=b - a, dps=(y - x) * 10**12 / (b - a))
    return result


def review(signals, warning_ps, *, end_ps=None):
    """复判单次 HOME 及预警。传 read_vcd 第三个返回值作为 end_ps 以计入末段静止。"""
    names = ("HOME", "PWM", "FWD", "REV")
    for key in (*names, "A", "B", "SCL", "SDA", "TX"):
        if not signals.get(key):
            raise ValueError(f"缺少 {key} 通道")
    last = max(rows[-1][0] for rows in signals.values() if rows)
    end = last if end_ps is None else end_ps
    if (
        type(warning_ps) is not int
        or type(end) is not int
        or end < last
        or not 0 < warning_ps < end
    ):
        raise ValueError("预警与采集终点须为窗口内的绝对整数 ps")
    pins = {k: motion._binary(signals[k], k) for k in names}
    home = motion._press(pins, "HOME")
    zero = motion._brake(pins, "HOME", home, "REV")
    if warning_ps < zero + QUIET or not motion._at(pins["HOME"], warning_ps):
        raise ValueError("HOME 尚未释放或预警前观察不足 100 ms")
    raw = motion.quadrature(signals["A"], signals["B"])
    if len({x % 4 for _, x in raw}) != 4:
        raise ValueError("AB 缺相或正交周期不完整")
    origin = motion._at(raw, zero)
    pos = [(t, x - origin) for t, x in raw]
    w = _memory(signals, zero, warning_ps)
    start = w["startPs"]
    tx = _confirmation(signals["TX"], w["endPs"], end, pos)
    bridge = max(pins[k][-1][0] for k in ("FWD", "REV"))
    brake = motion._braked_since(pins, end)
    if brake is None or bridge > start or brake > start + 11 * MS // 10:
        raise ValueError("紧急保存时未双低制动、PWM 未高使能或随后再次驱动")
    already = brake < warning_ps
    response = max(brake, warning_ps)
    # save() 先取 pos 再编码。只接受制动且前一页事务结束后、紧急 START 前实际出现过的计数。
    earliest = max(bridge, warning_ps + w["priorBusyPs"])
    samples = [motion._at(pos, earliest)] + [
        x for _, x in motion._between(pos, earliest, start)
    ]
    saved = w["readback"]["position"]
    if saved not in samples:
        raise ValueError("紧急页保存值与 AB 取样区间不符")
    drift = motion._between(pos, response, end)
    final = pos[-1][1]
    last_edge = pos[-1][0]
    quiet_since = max(response, last_edge)
    settled = end - quiet_since >= QUIET
    times = {
        "warning": warning_ps,
        "detectionUpperBound": bridge if bridge >= warning_ps else start,
        "bridgeLow": max(bridge, warning_ps),
        "brake": response,
        "writeStart": start,
        "writeStop": w["stopPs"],
        "lastNackStop": w["lastNackStopPs"],
        "readyAck": w["ackPs"],
        "readyStop": w["readyPs"],
        "readStart": w["readStartPs"],
        "readback": w["endPs"],
        "txStart": tx["startPs"],
        "confirm": tx["completePs"],
    }
    return {
        "function": "pass",
        "voltageEvidence": "simulatedAdcWarning",
        "physicalPowerLoss": "untested",
        "interruptedPage": "untested",
        "warningPs": warning_ps,
        "homePs": home,
        "zeroPs": zero,
        "zeroRaw": origin,
        "endPs": end,
        "endSource": "lastEdge" if end_ps is None else "capture",
        "detectionPs": None,
        "detectionBoundSource": "bridgeLow" if bridge >= warning_ps else "writeStart",
        "alreadyBraked": already,
        "brakeSincePs": brake,
        "eventPs": times,
        "delayPs": {k: t - warning_ps for k, t in times.items()},
        "warningSpeed": _speed(pos, warning_ps),
        "saveSpeed": _speed(pos, start),
        "positions": {k: motion._at(pos, t) for k, t in times.items()},
        "sampleFromPs": earliest,
        "savedPosition": saved,
        "finalPosition": final,
        "finalMinusSaved": final - saved,
        "brakeEdges": len(drift),
        "brakeDelta": final - motion._at(pos, response),
        "brakeToLastEdgePs": quiet_since - response,
        "settledPosition": final if settled else None,
        "lastAbPs": last_edge,
        "quietPs": end - quiet_since,
        "settled": settled,
        "settleDelayPs": quiet_since - warning_ps if settled else None,
        "emergency": w,
        "tx": tx,
    }


def cutoff_sweep(report, cuts_ps):
    """将预警后的供电截止点投影到原波形。截止同刻的事件按未完成计。"""
    times = report["delayPs"]
    stages = (
        "writeStart",
        "writeStop",
        "lastNackStop",
        "readyAck",
        "readyStop",
        "readStart",
        "readback",
        "txStart",
        "confirm",
    )
    result = []
    for cut in cuts_ps:
        if type(cut) is not int or cut < 0:
            raise ValueError("截断延时须为非负整数 ps")
        completed = [k for k in stages if times[k] < cut]
        result.append(
            {
                "cutPs": cut,
                "lastStage": completed[-1] if completed else None,
                "brake": report["alreadyBraked"] or times["brake"] < cut,
                "readback": times["readback"] < cut,
                "confirm": times["confirm"] < cut,
                "readbackMarginPs": cut - times["readback"],
                "confirmMarginPs": cut - times["confirm"],
            }
        )
    return result


def budget(
    report,
    *,
    capacitance_uf,
    current_ma,
    esr_mohm,
    warning_mv,
    minimum_mv,
    write_cycle_ps,
    dispatch_ps,
    phases_ps=(0, MS // 4, MS // 2, MS * 3 // 4, MS),
):
    """假设电容单轨恒流放电。相位为预警至下一次 ADC 触发的延时，含右端极限。"""
    assumptions = {
        "capacitanceUf": capacitance_uf,
        "currentMa": current_ma,
        "esrMohm": esr_mohm,
        "warningMv": warning_mv,
        "minimumMv": minimum_mv,
        "writeCyclePs": write_cycle_ps,
        "dispatchPs": dispatch_ps,
    }
    for k, v in assumptions.items():
        if type(v) is not int or v < (0 if k in ("esrMohm", "dispatchPs") else 1):
            raise ValueError(f"{k} 须为有效整数")
    phases = list(phases_ps)
    if not phases or any(type(t) is not int or not 0 <= t <= MS for t in phases):
        raise ValueError("ADC 相位须在 0 到 1 ms 内，单位为整数 ps")
    headroom = (warning_mv - minimum_mv) * 1000 - current_ma * esr_mohm
    hold = max(0, headroom) * capacitance_uf * 1000 // current_ma
    times = report["delayPs"]
    maxima = report["emergency"]["maxima"]
    # 一次轮询刚好错过就绪，再留一整次 START 到 STOP。12 tick 超时最早接近 11 ms。
    poll_wait = max(maxima["busyPs"], write_cycle_ps + 2 * maxima["pollPs"])
    poll_ok = poll_wait < 11 * MS
    page = maxima["pagePs"] + poll_wait + maxima["readPs"]
    tail = times["confirm"] - times["readback"]
    rows = []
    for busy in (0, page):
        for phase in phases:
            detect = phase + MS
            start = detect + busy + dispatch_ps
            read = start + page
            confirm = read + tail
            rows.append(
                {
                    "phasePs": phase,
                    "detectionPs": detect,
                    "priorBusyPs": busy,
                    "writeStartPs": start,
                    "writeStopPs": start + maxima["pagePs"],
                    "readyStopPs": read - maxima["readPs"],
                    "readbackPs": read,
                    "confirmPs": confirm,
                    "readbackMarginPs": hold - read,
                    "confirmMarginPs": hold - confirm,
                    "readbackFits": poll_ok and hold > read,
                    "confirmFits": poll_ok and hold > confirm,
                }
            )
    worst = max(rows, key=lambda row: row["confirmPs"])

    def minimum_uf(ps):
        if headroom <= 0 or not poll_ok:
            return None
        return ((ps + 1) * current_ma + headroom * 1000 - 1) // (headroom * 1000)

    return {
        "model": "assumedConstantCurrent",
        "physicalPowerLoss": "untested",
        "assumptions": assumptions,
        "headroomUv": headroom,
        "holdPs": hold,
        "pollWaitPs": poll_wait,
        "pollWithinTimeout": poll_ok,
        "pagePs": page,
        "observedCut": cutoff_sweep(report, [hold])[0],
        "phases": rows,
        "worst": worst,
        "minReadbackUf": minimum_uf(worst["readbackPs"]),
        "minConfirmUf": minimum_uf(worst["confirmPs"]),
    }
