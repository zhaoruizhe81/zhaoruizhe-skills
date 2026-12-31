"""Common input timeline for standalone demo diagnostics (measurement copies only)."""

import json
from pathlib import Path

if __package__:
    from .dual_cases import plan, wait, setpin, serial, press
else:
    from dual_cases import plan, wait, setpin, serial, press


def sequence():
    steps = []

    def observe(text, name):
        steps.extend(
            [
                {"regex": text, "source": "terminal"},
                wait(36),
                {"screenshot": name + ".png"},
            ]
        )

    observe("PRESS K1 MASTER", "master")
    steps.append(press("HOME1"))
    observe("PRESS K5 SLAVE", "slave")
    steps.append(press("HOME2"))
    observe("SEND G OR C", "zero")
    steps.append(serial("G"))
    observe("CLOSE BOTH", "close")
    steps.extend([setpin("OPEN1", 1), setpin("CLOSED1", 0)])
    observe("GRIP CO F00", "single")
    steps.extend([setpin("OPEN2", 1), setpin("CLOSED2", 0)])
    observe(r"M\+00[0-9][1-9][0-9] S\+\d+\|E[+-]\d+\|GRIP CC F00", "positive")
    observe(r"M-00[0-9][1-9][0-9] S-\d+\|E[+-]\d+\|GRIP CC F00", "negative")
    steps.append(setpin("LIMIT2", 0))
    observe("GRIP CC F21", "limit")
    steps.append(setpin("LIMIT2", 1))
    observe("SEND U", "stopped")
    steps.append(serial("u"))
    observe("SEND H OR G", "unlock")
    steps.append(serial("O"))
    steps.extend(
        [
            wait(50),
            setpin("CLOSED1", 1),
            setpin("OPEN1", 0),
            setpin("CLOSED2", 1),
            setpin("OPEN2", 0),
        ]
    )
    observe("GRIP OO F00", "opened")
    steps.append(serial("H"))
    observe("PRESS K1 MASTER", "again")
    return steps


def experiment(name):
    steps = [
        wait(80),
        press("HOME1"),
        wait(60),
        press("HOME2"),
        wait(100),
        serial("c"),
        wait(25),
        setpin("OPEN1", 1),
        setpin("CLOSED1", 0),
        wait(35),
        setpin("OPEN2", 1),
        setpin("CLOSED2", 0),
        wait(80),
        serial("M90,240;-60,220"),
    ]
    if name == "sequence":
        steps = sequence()
    elif name in ("load", "overlay"):
        steps += [
            wait(135),
            setpin("DRAG2", 1),
            wait(115),
            setpin("DRAG2", 0),
            wait(675 if name == "load" else 585),
            {"serial": "M4", "input": "RX1"},
            wait(25),
            setpin("MUTE1", 1),
            wait(540),
        ]
    elif name in ("limit", "held"):
        steps = [wait(510)]
    elif name == "display":
        steps += [wait(1830)]
    elif name == "boot":
        steps = [wait(240)]
    elif name == "typing":
        steps = [
            wait(90),
            press("HOME1"),
            wait(75),
            press("HOME2"),
            wait(135),
            {"serial": "g", "input": "RX1"},
            wait(420),
            {"serial": "\r\n", "input": "RX1"},
            wait(380),
            {"serial": "G\n", "input": "RX1"},
            wait(300),
            serial("o"),
            wait(270),
            {"serial": "M9", "input": "RX1"},
            wait(60),
            setpin("MUTE1", 1),
            wait(350),
        ]
    else:
        raise ValueError(name)
    p = plan(steps)
    del p["channels"]["RX2"], p["inputs"]["RX2"]
    if name == "limit":
        p["inputs"]["LIMIT2"]["idle"] = 0
    if name == "held":
        for axis in ("1", "2"):
            p["inputs"]["OPEN" + axis]["idle"] = 1
            p["inputs"]["CLOSED" + axis]["idle"] = 0
    if name == "sequence":
        p["tickMs"] = 20
        p["decoders"] = {"terminal": {"type": "uart", "pin": "CONSOLE1", "baud": 9600}}
    p["channels"].update(
        CTRL1="U1.PA0",
        CTRL2="U2.PA0",
        CONSOLE1="U1.PA2",
        CONSOLE2="U2.PA2",
        SCL="U1.PB13",
        SDA="U1.PB14",
    )
    return p


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "examples/demo/cases"
    out.mkdir(exist_ok=True, parents=True)
    for name in (
        "boot",
        "display",
        "load",
        "typing",
        "sequence",
        "overlay",
        "limit",
        "held",
    ):
        (out / f"{name}.json").write_bytes(
            (json.dumps(experiment(name), indent=2) + "\n").encode()
        )
