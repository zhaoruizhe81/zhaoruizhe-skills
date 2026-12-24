#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_examples —— 四个典型 8051 作业电路的完整可改示例。

每个函数都能直接跑出可打开的 .pdsprj。拿它当模板改，比从零写快得多。

用法（必须在装了 Proteus 的 Windows 机器上跑，因为要扫本机 .LIB）：
    set PROTEUS_HOME=E:\\Tools\\Proteus\\8.17
    python build_examples.py --out E:\\Projects\\Proteus\\gen

只造某一个：
    python build_examples.py --only e1_key

关键约定：PROGRAM 一律写裸文件名（如 e1_key.hex），不写绝对路径。
Proteus 以 .pdsprj 所在目录为基准解析，所以把 .hex 和工程丢同一个目录
就能直接跑，换机器、发给客户都不用改路径。
"""

import argparse
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

# proteus-auto 的位置：优先环境变量，其次是 skill 自带的 vendor 副本，
# 最后才是常见的本地克隆位置。
_PA_CANDIDATES = [
    os.environ.get("PROTEUS_AUTO_HOME"),
    os.path.join(SKILL_ROOT, "vendor", "proteus-auto"),
    r"C:\mcu\pa\proteus-auto",
    os.path.expanduser("~/proteus-auto"),
]
for _p in _PA_CANDIDATES:
    if _p and os.path.isdir(os.path.join(_p, "core")):
        sys.path.insert(0, _p)
        break
else:
    sys.exit("找不到 proteus-auto：请设 PROTEUS_AUTO_HOME 指向含 core/ 的目录")

from core.schematic import Schematic  # noqa: E402

import circuit_kit as kit  # noqa: E402


# ----------------------------------------------------------------- 实验一
def build_e1_key(out_dir):
    """4 个独立按键 + 8 只 LED。按 K1~K4 切换流水/反向/交替/闪烁。"""
    sch = Schematic("e1_key")
    u1 = kit.add_minimal_system(sch, program="e1_key.hex")
    # 按键上拉从 R9 起，避开 LED 限流占用的 R1~R8
    kit.add_keys(sch, u1, port="P1", start=0, count=4, pullup_start=9)
    kit.add_led_bar(sch, u1, port="P3", start=0, count=8, res_start=1)
    sch.layout_and_route()
    return kit.save(sch, os.path.join(out_dir, "e1_key.pdsprj"))


# ----------------------------------------------------------------- 实验二
def build_e2_matrix(out_dir):
    """4x4 矩阵键盘 + 共阳数码管显示键值。

    行线 P1.4~P1.7，列线 P1.0~P1.3，段选 P2 经 510R 限流。
    """
    sch = Schematic("e2_matrix")
    u1 = kit.add_minimal_system(sch, program="e2_matrix.hex")
    kit.add_matrix_keypad(sch, u1, rows=4, cols=4,
                          row_port="P1", row_start=4,
                          col_port="P1", col_start=0)
    kit.add_7seg_static(sch, u1, device="7SEG-COM-ANODE",
                        seg_port="P2", seg_start=0,
                        res_start=1, res_value="510",
                        ref="DS1", common="vcc")
    sch.layout_and_route()
    return kit.save(sch, os.path.join(out_dir, "e2_matrix.pdsprj"))


# ----------------------------------------------------------------- 实验三
def build_e3_scan(out_dir):
    """8 位数码管动态扫描。段选 A~H 接 P0.0~P0.7，位选 1~8 接 P2.0~P2.7。"""
    sch = Schematic("e3_scan")
    u1 = kit.add_minimal_system(sch, program="e3_scan.hex")
    kit.add_7seg_mpx8(sch, u1, device="7SEG-MPX8-CC-BLUE",
                      seg_port="P0", seg_start=0,
                      dig_port="P2", dig_start=0)
    sch.layout_and_route()
    return kit.save(sch, os.path.join(out_dir, "e3_scan.pdsprj"))


# ----------------------------------------------------------------- 实验四
def build_e4_stopwatch(out_dir):
    """两位数码管秒表：秒位 P0（经 1k 兼作上拉），0.1s 位 P2，启动键 P3.7。

    这里没有用 kit 的数码管封装，因为两只独立数码管各占一个端口，
    跟单只静态显示、多只动态扫描都不完全一样，手写更直白。
    """
    sch = Schematic("e4_stopwatch")
    u1 = kit.add_minimal_system(sch, program="e4_stopwatch.hex")

    # 两只共阴数码管，各占一个端口，段码互不相干
    for ref, at in (("DS1", (50, 20)), ("DS2", (50, -20))):
        sch.add(ref, "7SEG-COM-CAT-GRN", at=at)

    # 秒位：P0 无内部上拉，每段串 1k（既是限流也是上拉）
    for i, s in enumerate("ABCDEFG"):
        r_ref = "R%d" % (i + 1)
        sch.add(r_ref, "RES", at=(35, 20 - i * 5), properties={"VALUE": "1k"})
        sch.connect("%s.1" % r_ref, kit.ep(u1, "P0.%d" % i))
        sch.connect("%s.2" % r_ref, "DS1.%s" % s)

    # 0.1s 位：P2 有内部上拉，直连
    for i, s in enumerate("ABCDEFG"):
        sch.connect("DS2.%s" % s, kit.ep(u1, "P2.%d" % i))

    sch.tie_ground("DS1.COM", "DS2.COM", ref=kit._next_term_ref(sch, "GND"))

    # 启动/清零键：一端接 P3.7，一端接地
    sch.add("K1", "BUTTON", at=(-40, -30))
    sch.connect("K1.1", kit.ep(u1, "P3.7"))
    sch.tie_ground("K1.2", ref=kit._next_term_ref(sch, "GND"))

    sch.layout_and_route()
    return kit.save(sch, os.path.join(out_dir, "e4_stopwatch.pdsprj"))


EXAMPLES = [
    ("e1_key", build_e1_key),
    ("e2_matrix", build_e2_matrix),
    ("e3_scan", build_e3_scan),
    ("e4_stopwatch", build_e4_stopwatch),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=".", help="输出目录")
    ap.add_argument("--only", default=None, help="只造某一个，如 e1_key")
    a = ap.parse_args()

    out_dir = os.path.abspath(a.out)
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)

    todo = EXAMPLES if not a.only else [x for x in EXAMPLES if x[0] == a.only]
    if not todo:
        sys.exit("未知的 --only 值：%s（可选：%s）"
                 % (a.only, ", ".join(n for n, _ in EXAMPLES)))

    fail = 0
    for name, fn in todo:
        try:
            fn(out_dir)
        except Exception:
            fail += 1
            print("FAIL %s" % name)
            traceback.print_exc()
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
