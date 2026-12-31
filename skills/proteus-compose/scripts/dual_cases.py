"""Generate the time-aligned Proteus experiments from a common dual-axis fixture."""

import argparse
import json
from pathlib import Path

PINS = dict(
    A="PA8",
    B="PA9",
    PWM="PA6",
    FWD="PB0",
    REV="PB1",
    TX="PB6",
    HOME="PB3",
    LIMIT="PB4",
    CLOSED="PB5",
    OPEN="PB8",
    CLAMP="PB9",
    ALARM="PB10",
    STOP="PA15",
    RX="PA3",
    MUTE="PA4",
    BAD="PA5",
    DRAG="PA7",
    BRAKE="PB12",
)
MS = 10**9


def wait(n):
    return {"delayMs": n}


def serial(line, axis=1):
    return {"input": f"RX{axis}", "serial": line + "\r"}


def setpin(name, value):
    return {"drive": name, "value": value}


def press(name):
    return {"press": name, "durationMs": 15}


def plan(steps):
    channels = {f"{k}{i}": f"U{i}.{v}" for i in (1, 2) for k, v in PINS.items()}
    inputs = {}
    for i in (1, 2):
        for name in [
            "RX",
            "HOME",
            "OPEN",
            "CLOSED",
            "LIMIT",
            "MUTE",
            "BAD",
            "DRAG",
            "BRAKE",
        ]:
            p = name + str(i)
            if name == "RX":
                d = dict(type="serial", baud=9600)
            elif name == "HOME":
                d = dict(type="button")
            else:
                d = dict(type="digital", idle=int(name in ("LIMIT", "CLOSED")))
            inputs[p] = dict(pin=p, **d)
    return dict(
        schemaVersion=1,
        tickMs=5,
        timeoutMs=5000,
        channels=channels,
        inputs=inputs,
        steps=[{"action": "start"}, wait(40), *steps],
    )


def jaws(closing):
    cmd, old, new = ("C", "OPEN", "CLOSED") if closing else ("O", "CLOSED", "OPEN")
    return [
        serial(cmd),
        serial(cmd, 2),
        wait(10),
        setpin(old + "1", 1),
        setpin(old + "2", 1),
        wait(15),
        setpin(new + "1", 0),
        setpin(new + "2", 0),
        wait(25),
    ]


HOME = [serial("H"), wait(60), press("HOME1"), wait(55), press("HOME2"), wait(140)]
READY = HOME + jaws(True)
MOVE = serial("M380,420")


def cases():
    cases = {
        "jog": [
            serial("J240"),
            wait(45),
            serial("J360", 2),
            wait(40),
            serial("J-380"),
            wait(40),
            serial("J0"),
            wait(20),
            serial("J-240", 2),
            wait(40),
            serial("J0", 2),
            wait(90),
        ],
        "home_timeout": [serial("H"), wait(650), MOVE, wait(40)],
        "incomplete": HOME
        + [
            serial("C"),
            serial("C", 2),
            setpin("OPEN1", 1),
            setpin("CLOSED1", 0),
            MOVE,
            wait(270),
        ],
        "conflict": HOME + [setpin("CLOSED2", 0), wait(50)],
    }
    cases["slave_timeout"] = [
        serial("H"),
        wait(60),
        press("HOME1"),
        wait(640),
        MOVE,
        wait(40),
    ]
    for name, ff, cross, offset in [
        ("base", 0, 0, 0),
        ("feed", 1, 0, 0),
        ("offset", 1, 0, 12),
    ]:
        cases[name] = [
            *READY,
            serial(f"F{ff}"),
            serial(f"K{cross}"),
            serial(f"D{offset}"),
            wait(20),
            serial("M90,300;-60,240"),
            wait(1950),
            *jaws(False),
            wait(60),
        ]
    cases["invalid"] = [
        *READY,
        serial("M2000,300"),
        serial("M50,0"),
        serial("M60,200;"),
        {"input": "RX1", "serial": "M40,300"},
        wait(100),
        serial(""),
        wait(45),
    ]
    running = [*READY, MOVE, wait(180)]
    for name, p in [
        ("master_limit", "LIMIT1"),
        ("slave_limit", "LIMIT2"),
        ("lost", "CLOSED1"),
    ]:
        cases[name] = [
            *running,
            setpin(p, int(p == "CLOSED1")),
            wait(20),
            MOVE,
            wait(140),
        ]
    for name, pins in [
        ("one", ["MUTE1"]),
        ("both", ["MUTE1", "MUTE2"]),
        ("corrupt", ["BAD2"]),
    ]:
        cases[name] = [
            *running,
            *[setpin(p, 1) for p in pins],
            wait(70),
            *[setpin(p, 0) for p in pins],
            wait(130),
            MOVE,
            wait(40),
            serial("U"),
            serial("U", 2),
            wait(50),
            *jaws(False),
            *HOME,
            wait(30),
        ]
    cases["resync"] = [*cases["one"], *jaws(True), serial("M45,200"), wait(900)]
    cases["jam"] = [*running, setpin("BRAKE2", 1), wait(300)]
    for name, duration in [
        ("brief", 190),
        ("slow", 360),
        ("sync", 680),
        ("recover", 240),
    ]:
        cases[name] = [
            *running,
            setpin("DRAG2", 1),
            wait(duration),
            setpin("DRAG2", 0),
            wait(450),
        ]
    for name, k in [("load", 0), ("cross", 1)]:
        cases[name] = [
            *READY,
            serial(f"K{k}"),
            MOVE,
            wait(180),
            setpin("DRAG2", 1),
            wait(190),
            setpin("DRAG2", 0),
            wait(400),
        ]
    cases["track"] = [
        *READY,
        serial("M600,600"),
        wait(180),
        setpin("DRAG1", 1),
        wait(540),
    ]
    return {k: plan(v) for k, v in cases.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-o", type=Path, required=True)
    dest = ap.parse_args().o
    dest.mkdir(parents=True)
    for name, data in cases().items():
        (dest / (name + ".json")).write_bytes(
            (json.dumps(data, indent=2) + "\n").encode()
        )
