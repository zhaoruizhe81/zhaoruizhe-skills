# -*- coding: utf-8 -*-
"""自动布局 (Sugiyama) 与二维半格 A* 正交自动布线引擎单元测试。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.lib_scanner import ProteusLibScanner
from core.schematic import Schematic


def main() -> None:
    scanner = ProteusLibScanner()
    sch = Schematic("74LS160 Counter Test", scanner=scanner)
    sch.add("U1", "74LS160")
    sch.add("U2", "74LS10", part="A")
    sch.add("DISP1", "7SEG-BCD")
    sch.add("CLK1", "DCLOCK", properties={"FREQ": "2Hz"})

    sch.tie_ground("U1.D0", "U1.D1", "U1.D2", "U1.D3")
    sch.tie_power("U1.ENP", "U1.ENT", "U1.LOAD")
    sch.connect("CLK1.OUT", "U1.CLK")
    sch.connect("U1.Q0", "U2.A", "DISP1.D0")
    sch.connect("U1.Q1", "U2.B", "DISP1.D1")
    sch.connect("U1.Q2", "U2.C", "DISP1.D2")
    sch.connect("U1.Q3", "DISP1.D3")
    sch.connect("U2.Y", "U1.MR")

    routing = sch.layout_and_route()
    assert len(routing.routed_nets) == len(sch.nets)
    print(
        f"[PASS] 自动布局与 A* 自动布线测试通过: 元件={len(sch.components)}, "
        f"网络={len(routing.routed_nets)}, 折点={routing.stats['total_bends']}"
    )


if __name__ == "__main__":
    main()
