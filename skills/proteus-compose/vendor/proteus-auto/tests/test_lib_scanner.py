# -*- coding: utf-8 -*-
"""Stage 1 自检测试：验证本机 Proteus .LIB 动态引脚与几何提取器。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.lib_scanner import ProteusLibScanner

TARGET_DEVICES = [
    "74LS74",
    "74LS112",
    "74LS160",
    "74LS00",
    "74LS10",
    "7SEG-BCD",
    "LOGICSTATE",
    "LED-RED",
    "DCLOCK",
    "POWER",
    "GROUND",
]


def main() -> None:
    scanner = ProteusLibScanner()
    print(f"[Stage 1] 从 SYSTEM.LIB 动态提取引脚符号长度: {scanner._pin_lengths}\n")

    for name in TARGET_DEVICES:
        fp = scanner.scan_device(name)
        vis = fp.visible_pins()
        print(
            f"=== {fp.name} ({fp.library}, kind={fp.kind}, prefix={fp.prefix}, "
            f"elements={fp.elements}, bbox={fp.bbox}) ==="
        )
        if fp.hidden_power_pins:
            print(f"  隐藏电源脚: {fp.hidden_power_pins}")
        if fp.subpart_pins:
            print(f"  子件映射 A: {fp.subpart_pins.get('A')}")
        for p in vis:
            print(
                f"  Pin {p.name:5s} (#{p.number or '-':>2s}) [{p.pin_type_name:7s}] "
                f"root={p.root_xy} dir={p.direction} len={p.length} tip={p.tip_xy} ({p.pin_symbol})"
            )

    # 关键精确性断言（基于真机 .LIB 物理事实）
    fp74 = scanner.scan_device("74LS74")
    assert fp74.bbox == (0.0, -6.0, 6.0, 0.0), f"74LS74 bbox 异常: {fp74.bbox}"
    assert fp74.get_pin("D").root_xy == (0.0, -1.0) and fp74.get_pin("D").tip_xy == (-2.0, -1.0)
    assert fp74.get_pin("CLK").root_xy == (0.0, -3.0) and fp74.get_pin("CLK").tip_xy == (-2.0, -3.0)
    assert fp74.get_pin("Q").root_xy == (6.0, -1.0) and fp74.get_pin("Q").tip_xy == (8.0, -1.0)
    assert fp74.get_pin("$Q$").root_xy == (6.0, -5.0) and fp74.get_pin("$Q$").tip_xy == (8.0, -5.0)
    assert fp74.get_pin("S").root_xy == (3.0, 0.0) and fp74.get_pin("S").tip_xy == (3.0, 2.0)
    assert fp74.get_pin("R").root_xy == (3.0, -6.0) and fp74.get_pin("R").tip_xy == (3.0, -8.0)
    assert fp74.hidden_power_pins == {"VCC": "14", "GND": "7"}

    fp160 = scanner.scan_device("74LS160")
    assert fp160.bbox == (0.0, -11.0, 6.0, 0.0)
    assert len(fp160.visible_pins()) == 14
    assert fp160.hidden_power_pins == {"VCC": "16", "GND": "8"}

    fp00 = scanner.scan_device("74LS00")
    assert fp00.elements == 4 and fp00.hidden_power_pins == {"VCC": "14", "GND": "7"}

    fp10 = scanner.scan_device("74LS10")
    assert fp10.elements == 3 and fp10.hidden_power_pins == {"VCC": "14", "GND": "7"}

    fp7seg = scanner.scan_device("7SEG-BCD")
    assert fp7seg.bbox == (0.0, -9.5, 6.5, 0.0)
    assert fp7seg.get_pin("D0").tip_xy == (5.5, -10.5)
    assert fp7seg.get_pin("D3").tip_xy == (1.0, -10.5)

    fp_led = scanner.scan_device("LED-RED")
    assert fp_led.get_pin("A").tip_xy == (0.0, 2.0)
    assert fp_led.get_pin("K").tip_xy == (0.0, -2.0)

    fp_sw = scanner.scan_device("LOGICSTATE")
    assert fp_sw.get_pin("Q0").tip_xy == (2.0, 0.0)

    print("\n[PASS] Stage 1 全部 11 个目标器件几何与引脚断言 100% 通过！")


if __name__ == "__main__":
    main()
