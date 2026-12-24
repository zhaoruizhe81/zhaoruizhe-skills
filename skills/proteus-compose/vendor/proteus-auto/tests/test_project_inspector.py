# -*- coding: utf-8 -*-
"""反向工程解析器与智能查错诊断引擎 (ProteusProjectInspector) 单元测试。"""

from __future__ import annotations

import struct
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.dsn_builder import DsnBuilder, WIRE_STYLE_HEADER, _nm
from core.lib_scanner import ProteusLibScanner
from core.project_inspector import ProteusProjectInspector
from core.schematic import Schematic


def main() -> None:
    scanner = ProteusLibScanner()
    inspector = ProteusProjectInspector(scanner=scanner)
    builder = DsnBuilder()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        # 1. 验证正常工程反向解析 0 错误
        sch_ok = Schematic("Healthy Circuit", scanner=scanner)
        sch_ok.add("U1", "74LS74", part="A")
        sch_ok.add("CLK1", "DCLOCK", properties={"FREQ": "2Hz"})
        sch_ok.add("D1", "LED-RED")
        sch_ok.connect("CLK1.OUT", "U1.CLK")
        sch_ok.connect("U1.$Q$", "U1.D")
        sch_ok.tie_power("U1.S")
        sch_ok.tie_power("U1.R")
        sch_ok.connect("U1.Q", "D1.A")
        sch_ok.tie_ground("D1.K")

        ok_prj = tmp / "healthy.pdsprj"
        builder.build_pdsprj(sch_ok, ok_prj)
        rep_ok = inspector.inspect_pdsprj(ok_prj, expected_schematic=sch_ok)
        assert not rep_ok.issues, f"正常工程不应报错: {rep_ok.summary_text()}"
        print("[PASS] 正常工程反向解析测试通过 (0 错误)")

        # 2. 验证故障工程诊断（视觉假连线 + 控制脚悬空 + 数码管高低位颠倒）
        sch_bad = Schematic("Faulty Circuit", scanner=scanner)
        sch_bad.add("U1", "74LS160")
        sch_bad.add("U2", "74LS10", part="A")
        sch_bad.add("DISP1", "7SEG-BCD")
        sch_bad.add("CLK1", "DCLOCK", properties={"FREQ": "2Hz"})
        sch_bad.tie_ground("U1.D0", "U1.D1", "U1.D2", "U1.D3")
        sch_bad.tie_power("U1.ENT", "U1.LOAD")  # 故意漏接 U1.ENP
        sch_bad.connect("U1.Q0", "U2.A", "DISP1.D3")  # 故意高低位颠倒
        sch_bad.connect("U1.Q1", "U2.B", "DISP1.D1")
        sch_bad.connect("U1.Q2", "U2.C", "DISP1.D2")
        sch_bad.connect("U1.Q3", "DISP1.D0")
        sch_bad.connect("U2.Y", "U1.MR")

        bad_prj = tmp / "faulty.pdsprj"
        builder.build_pdsprj(sch_bad, bad_prj)

        # 注入一根距离 U1.CLK 尖端 0.5 格的视觉假连线
        first_rep = inspector.inspect_pdsprj(bad_prj)
        u1_comp = next(c for c in first_rep.components if c.ref == "U1")
        clk_pin = next(p for p in u1_comp.pins if p.pin_name == "CLK")
        clk_comp = next(c for c in first_rep.components if c.ref == "CLK1")
        clk_out = clk_comp.pins[0]

        fake_wire = bytearray([0x00]) + WIRE_STYLE_HEADER + struct.pack("<H", 2)
        fake_wire += struct.pack("<ii", _nm(clk_out.tip_xy[0]), _nm(clk_out.tip_xy[1]))
        fake_wire += struct.pack("<ii", _nm(clk_pin.tip_xy[0] - 0.5), _nm(clk_pin.tip_xy[1]))

        with zipfile.ZipFile(bad_prj, "r") as zin:
            files = {n: zin.read(n) for n in zin.namelist()}
        dsn = files["ROOT.DSN"]
        c1 = dsn.find(b"ISIS CIRCUIT FILE")
        c2 = dsn.find(b"ISIS CIRCUIT FILE", c1 + 20)
        pre4 = struct.unpack_from("<I", dsn, c1 - 4)[0]
        insert_pos = c2 - 1
        delta = len(fake_wire)
        tail_patched = DsnBuilder._patch_tail_sheet_offsets(dsn[pre4:], c1, c2, c1, c2 + delta)
        files["ROOT.DSN"] = (
            dsn[: c1 - 4]
            + struct.pack("<I", pre4 + delta)
            + dsn[c1:insert_pos]
            + bytes(fake_wire)
            + dsn[insert_pos:pre4]
            + tail_patched
        )
        with zipfile.ZipFile(bad_prj, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for fn, fd in files.items():
                zout.writestr(fn, fd)

        rep_bad = inspector.inspect_pdsprj(bad_prj)
        codes = {i.code for i in rep_bad.issues}
        assert "FAKE_CONNECTION" in codes
        assert "FLOATING_CONTROL_PIN" in codes
        assert "7SEG_BIT_ORDER_REVERSED" in codes
        print("[PASS] 故障工程智能查错诊断测试通过:", sorted(codes))


if __name__ == "__main__":
    main()
