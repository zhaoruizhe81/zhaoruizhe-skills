#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""circuit_kit —— 单片机作业高频电路接线器。

把 8051 作业里反复出现的几种电路（最小系统、按键、LED 排、矩阵键盘、
数码管）封装成一行调用，省掉手写一长串 add/connect。

用法：
    import sys; sys.path.insert(0, r'<skill 路径>\\vendor\\proteus-auto')
    sys.path.insert(0, r'<本 skill>/scripts')
    from core.schematic import Schematic
    from circuit_kit import add_minimal_system, add_keys, add_led_bar, save

    sch = Schematic("e1_key")
    u1 = add_minimal_system(sch, program="e1_key.hex")
    add_keys(sch, u1, port="P1", count=4)
    add_led_bar(sch, u1, port="P3", count=8)
    save(sch, r"E:\\Projects\\Proteus\\proj\\gen\\e1_key.pdsprj")

所有函数返回被创建的主要器件实例，方便调用方继续接线。
"""

import os
import sys

# ---------------------------------------------------------------- 引脚工具

def pin_name(inst, prefix):
    """精确名优先，低有效别名或前缀必须唯一，保留库中的完整引脚名。"""
    def normalize(name):
        return name.upper().lstrip('/~').replace('$', '')

    names = [p.name for p in inst.footprint.visible_pins()]
    want = prefix.upper()
    key = normalize(want)
    matches = [name for name in names if name.upper() == want]
    if not matches:
        matches = [name for name in names if normalize(name) == key]
    if not matches:
        matches = [name for name in names if normalize(name).startswith(key)]
    ref = getattr(inst, 'ref', '?')
    if not matches:
        raise KeyError(f"器件 {ref} 没有以 {prefix!r} 开头的引脚；可用引脚：{names}")
    if len(matches) > 1:
        raise ValueError(f"器件 {ref} 引脚 {prefix!r} 有歧义，候选：{matches}")
    return matches[0]


def ep(inst_or_ref, prefix=None):
    """拼端点字符串。

    ep(u1, "P1.0")        -> "U1.P1.0"
    ep("U1", "P1.0")      -> "U1.P1.0"
    """
    if isinstance(inst_or_ref, str):
        ref = inst_or_ref
        name = prefix
    else:
        ref = inst_or_ref.ref
        name = pin_name(inst_or_ref, prefix)
    return "%s.%s" % (ref, name)


def portpin(port, idx):
    """端口号拼引脚名：portpin("P1", 0) -> "P1.0"。

    注意点号不能省。写成 "P%d" 会得到 "P10"，而库里根本没有这个引脚名。
    """
    return "%s.%d" % (port.rstrip("."), idx)


def ports(inst, prefix, start, count):
    """批量取引脚，如 ports(u1, "P1", 0, 8) -> ['U1.P1.0', ... 'U1.P1.7']。"""
    out = []
    for i in range(count):
        out.append(ep(inst, portpin(prefix, start + i)))
    return out


# ------------------------------------------------------------ 终端 ref 计数
# 同一个 Schematic 上多次调用会出现多个 VCC/GND 终端，位号必须唯一。
# 计数随图释放，避免 Python 重用对象地址时沿用旧图的位号。


def _next_term_ref(sch, kind):
    d = vars(sch).setdefault('_kit_term_counter', {})
    d[kind] = d.get(kind, 0) + 1
    while f"{kind}{d[kind]}" in sch.components:
        d[kind] += 1
    return "%s%d" % (kind, d[kind])


# -------------------------------------------------------------- 最小系统

def add_minimal_system(sch, ref="U1", device="AT89C51", at=(0, 0),
                       clock="12000000", program=None,
                       xtal_refs=("Y1", "C1", "C2"), xtal_value="12MHz",
                       cap_value="22pF", extra_properties=None):
    """MCU + 晶振 + 两只 22pF + RST 接地 + EA 接 VCC。

    这四样缺任何一样，Proteus 都能打开工程、能启动仿真、日志还不报错，
    但程序一行都不执行。只设 CLOCK 属性不够——AT89C51 模型需要真实晶振
    电路才起振。所以这里统一补齐，不要在外面另外接线。

    program 支持绝对路径或相对工程目录的裸文件名（如 "e1_key.hex"），
    后者只要把 .hex 和 .pdsprj 放同一目录即可，换机器不用改路径。
    """
    props = {"CLOCK": clock}
    if program:
        props["PROGRAM"] = program
    if extra_properties:
        props.update(extra_properties)

    u1 = sch.add(ref, device, at=at, properties=props)

    y1, c1, c2 = xtal_refs
    sch.add(y1, "CRYSTAL", at=(-22, 0), properties={"VALUE": xtal_value, "FREQ": xtal_value})
    sch.add(c1, "CAP", at=(-32, 5), properties={"VALUE": cap_value})
    sch.add(c2, "CAP", at=(-32, -5), properties={"VALUE": cap_value})

    sch.connect(ep(u1, "XTAL1"), "%s.1" % y1, "%s.1" % c1)
    sch.connect(ep(u1, "XTAL2"), "%s.2" % y1, "%s.1" % c2)
    sch.tie_ground("%s.2" % c1, "%s.2" % c2, ref=_next_term_ref(sch, "GND"))
    sch.tie_ground(ep(u1, "RST"), ref=_next_term_ref(sch, "GND"))
    sch.tie_power(ep(u1, "$EA$"), ref=_next_term_ref(sch, "PWR"))
    return u1


# ------------------------------------------------------------------ 按键

def add_keys(sch, u1, port="P1", start=0, count=4,
             ref_prefix="K", ref_start=1,
             pullup_value="10k", pullup_prefix="R", pullup_start=9,
             at=(-40, 20), dx=8, dy=10, active_low=True):
    """一组独立按键，每个配一只上拉/下拉电阻。

    active_low=True（8051 的常规写法）：键一端接 IO，另一端接 GND，
    IO 上挂 10k 到 VCC。按下读到低。
    active_low=False：键一端接 IO，另一端接 VCC，IO 挂 10k 到 GND。

    pullup_start 用来避开 LED 限流电阻的位号（R1~R8 已被 LED 占用时，
    按键上拉从 R9 开始，否则 ref 冲突会直接报错）。
    """
    keys, vcc_pins, gnd_pins = [], [], []
    for i in range(count):
        idx = ref_start + i
        k_ref = "%s%d" % (ref_prefix, idx)
        r_ref = "%s%d" % (pullup_prefix, pullup_start + i)
        x = at[0] + i * dx
        sch.add(k_ref, "BUTTON", at=(x, at[1]))
        sch.add(r_ref, "RES", at=(x, at[1] + dy),
                properties={"VALUE": pullup_value})
        sch.connect("%s.1" % k_ref, ep(u1, portpin(port, start + i)),
                    "%s.1" % r_ref)
        if active_low:
            gnd_pins.append("%s.2" % k_ref)
            vcc_pins.append("%s.2" % r_ref)
        else:
            vcc_pins.append("%s.2" % k_ref)
            gnd_pins.append("%s.2" % r_ref)
        keys.append(k_ref)

    # 逐脚各挂一个 VCC/GND 符号，而不是把一排引脚拉成一条十几格的长总线。
    # 长总线的平行线数等于跨度，通道常常塞不下；Proteus 里同一个 VCC 符号
    # 本来就是全局同网，每个引脚各挂一个才是常规画法，布线也最省事。
    for p in vcc_pins:
        sch.tie_power(p, ref=_next_term_ref(sch, "PWR"))
    for p in gnd_pins:
        sch.tie_ground(p, ref=_next_term_ref(sch, "GND"))
    return keys


# --------------------------------------------------------------- LED 排

def add_led_bar(sch, u1, port="P3", start=0, count=8,
                led_prefix="LED", led_start=1,
                res_prefix="R", res_start=1, res_value="220",
                at=(50, 0), dy=-6, dx=12, active_low=True):
    """一排 LED，每只串一只限流电阻接 IO。

    active_low=True：LED 阳极经电阻接 VCC，阴极接 IO，IO 拉低点亮
    （8051 灌电流能力强，作业里通常这么接）。
    """
    vcc_pins, gnd_pins = [], []
    for i in range(count):
        led_ref = "%s%d" % (led_prefix, led_start + i)
        r_ref = "%s%d" % (res_prefix, res_start + i)
        sch.add(led_ref, "LED-GREEN", at=(at[0], at[1] + i * dy))
        sch.add(r_ref, "RES", at=(at[0] + dx, at[1] + i * dy),
                properties={"VALUE": res_value})
        io = ep(u1, portpin(port, start + i))
        if active_low:
            # 阳极经电阻到 VCC，阴极接 IO，IO 拉低点亮
            sch.connect("%s.A" % led_ref, "%s.1" % r_ref)
            sch.connect("%s.K" % led_ref, io)
            vcc_pins.append("%s.2" % r_ref)
        else:
            # IO 经电阻到阳极，阴极接地，IO 拉高点亮
            sch.connect("%s.1" % r_ref, io)
            sch.connect("%s.2" % r_ref, "%s.A" % led_ref)
            gnd_pins.append("%s.K" % led_ref)
    for p in vcc_pins:
        sch.tie_power(p, ref=_next_term_ref(sch, "PWR"))
    for p in gnd_pins:
        sch.tie_ground(p, ref=_next_term_ref(sch, "GND"))
    return None


# ------------------------------------------------------------ 矩阵键盘

def add_matrix_keypad(sch, u1, rows=4, cols=4,
                      row_port="P1", row_start=4,
                      col_port="P1", col_start=0,
                      ref_prefix="K", at=(-45, 40), dx=6, dy=6):
    """4x4 矩阵键盘。行线一端、列线另一端，交点处各放一个 BUTTON。

    位号用十六进制 K0~KF，和作业里的编号习惯一致。
    """
    keys = []
    for i in range(rows * cols):
        r, c = divmod(i, cols)
        ref = "%s%X" % (ref_prefix, i)
        sch.add(ref, "BUTTON", at=(at[0] + c * dx, at[1] - r * dy))
        keys.append(ref)

    for r in range(rows):
        row_pins = ["%s%X.1" % (ref_prefix, r * cols + c) for c in range(cols)]
        sch.connect(*row_pins, ep(u1, portpin(row_port, row_start + r)))
    for c in range(cols):
        col_pins = ["%s%X.2" % (ref_prefix, r * cols + c) for r in range(rows)]
        sch.connect(*col_pins, ep(u1, portpin(col_port, col_start + c)))
    return keys


# --------------------------------------------------------------- 数码管

SEG_NAMES = "ABCDEFG"


def add_7seg_static(sch, u1, device="7SEG-COM-ANODE",
                    seg_port="P2", seg_start=0,
                    res_prefix="R", res_start=1, res_value="510",
                    ref="DS1", at=(50, 0), common="vcc",
                    seg_names=SEG_NAMES):
    """单只共阳/共阳数码管，每段串一只限流电阻接 IO。

    common="vcc" 表示共阳（COM 接 VCC），"gnd" 表示共阴。
    共阳数码管段码为低有效，共阴为高有效，写固件时别搞反。
    """
    ds = sch.add(ref, device, at=at)
    for i, s in enumerate(seg_names):
        r_ref = "%s%d" % (res_prefix, res_start + i)
        sch.add(r_ref, "RES", at=(at[0] - 15, at[1] - i * 5),
                properties={"VALUE": res_value})
        sch.connect("%s.1" % r_ref, ep(u1, portpin(seg_port, seg_start + i)))
        sch.connect("%s.2" % r_ref, "%s.%s" % (ref, s))
    if common == "vcc":
        sch.tie_power("%s.COM" % ref, ref=_next_term_ref(sch, "PWR"))
    else:
        sch.tie_ground("%s.COM" % ref, ref=_next_term_ref(sch, "GND"))
    return ds


def add_7seg_mpx8(sch, u1, device="7SEG-MPX8-CC-BLUE",
                  seg_port="P0", seg_start=0,
                  dig_port="P2", dig_start=0,
                  ref="DS1", at=(30, 0), seg_names="ABCDEFGH"):
    """8 位动态扫描数码管：段选直接接 IO，位选 1~8 直接接 IO。

    注意：这类器件在 Proteus 画布上可能不跟随电平刷新（恒显示 8），
    引脚电平是对的。这是器件模型问题，不是接线问题——别在这上面
    反复改电路，先把引脚颜色截图确认电平正确。
    """
    ds = sch.add(ref, device, at=at)
    for i, s in enumerate(seg_names):
        sch.connect("%s.%s" % (ref, s), ep(u1, portpin(seg_port, seg_start + i)))
    for i in range(8):
        sch.connect("%s.%d" % (ref, i + 1), ep(u1, portpin(dig_port, dig_start + i)))
    return ds


# ------------------------------------------------------------------ 输出

def save(sch, path, auto_route=False):
    """布线（可选）并写出 .pdsprj。

    auto_route=False 时沿用调用方之前自己做的 layout_and_route()。
    传 True 会在这里再跑一次自动布线。
    """
    from core.dsn_builder import DsnBuilder
    if auto_route:
        sch.layout_and_route()
    out_dir = os.path.dirname(os.path.abspath(path))
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    p = DsnBuilder().build_pdsprj(sch, path)
    print("SAVED %s (%d bytes)" % (p, os.path.getsize(p)))
    return p
