# -*- coding: utf-8 -*-
"""Proteus-Auto 标准 MCP (Model Context Protocol) Server (stdio JSON-RPC 2.0)。

无需额外第三方 MCP SDK 依赖，直接基于标准库实现 MCP 2024-11-05 协议规范，
可无缝接入 Claude Desktop、Cursor、Antigravity、Windsurf 及 DeepSeek Agent。

暴露工具 (Tools)：
1. `proteus_search_devices` : 在本机 Proteus 元件库中按关键词检索可用器件名与所属库文件；
2. `proteus_inspect_device` : 动态提取任意器件的包围盒、引脚名称/编号/网格坐标/外伸方向与多子件映射；
3. `proteus_build_circuit`  : 接收 JSON 电路拓扑描述，全自动执行 Sugiyama 布局、A* 避障正交布线、
                             合成 `.pdsprj`、真机编译 `.SDF` 100% 集合校验、运行 VSM 仿真并导出 300 DPI 画布截图。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.lib_scanner import ProteusLibScanner
from core.project_inspector import ProteusProjectInspector
from core.schematic import Schematic

_SCANNER: ProteusLibScanner | None = None


def get_scanner() -> ProteusLibScanner:
    global _SCANNER
    if _SCANNER is None:
        _SCANNER = ProteusLibScanner()
        _SCANNER._ensure_indexed()
    return _SCANNER


TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "name": "proteus_search_devices",
        "description": "在本机安装的 Proteus .LIB 元件库中按关键词搜索器件名称（支持 50,000+ 器件零配置检索）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "器件名关键词（如 '74LS', 'AT89C51', 'LED', '7SEG'）",
                },
                "limit": {
                    "type": "integer",
                    "description": "最大返回条数（默认 25）",
                    "default": 25,
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "proteus_inspect_device",
        "description": "动态提取指定 Proteus 器件的精确几何包围盒、全部引脚网格坐标、朝向 (L/R/U/D)、多子件映射与隐藏电源脚。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "device": {
                    "type": "string",
                    "description": "精确器件型号名（如 '74LS74', '74LS160', '7SEG-BCD', 'LOGICSTATE'）",
                }
            },
            "required": ["device"],
        },
    },
    {
        "name": "proteus_build_circuit",
        "description": "根据声明式 JSON 电路拓扑（器件列表 + 连接网络），全自动执行分层布局、A* 避障正交布线、生成 .pdsprj 工程、编译原生 .SDF 网表 100% 校验、运行 VSM 仿真并导出带原生画布网格的 300 DPI PNG 截图。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tag": {
                    "type": "string",
                    "description": "输出工程文件名标识（如 'counter_mod10'）",
                },
                "title": {
                    "type": "string",
                    "description": "原理图标题",
                },
                "out_dir": {
                    "type": "string",
                    "description": "输出目录绝对路径",
                },
                "sim_seconds": {
                    "type": "number",
                    "description": "VSM 仿真运行时长（秒，默认 2.2）",
                    "default": 2.2,
                },
                "components": {
                    "type": "array",
                    "description": "器件列表，每项含 ref, device, 可选 part ('A'..'D'), properties (字典), at ([x,y])",
                    "items": {
                        "type": "object",
                        "properties": {
                            "ref": {"type": "string"},
                            "device": {"type": "string"},
                            "part": {"type": "string", "default": "A"},
                            "properties": {"type": "object"},
                        },
                        "required": ["ref", "device"],
                    },
                },
                "nets": {
                    "type": "array",
                    "description": "信号连接列表，每项为引脚端点数组（如 ['CLK1.OUT', 'U1.CLK']）",
                    "items": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
                "power_pins": {
                    "type": "array",
                    "description": "需要就近接入 +5V (POWER) 的引脚列表（如 ['U1.ENP', 'U1.ENT']）",
                    "items": {"type": "string"},
                },
                "ground_pins": {
                    "type": "array",
                    "description": "需要就近接入 GND (GROUND) 的引脚列表（如 ['U1.D0', 'D1.K']）",
                    "items": {"type": "string"},
                },
            },
            "required": ["tag", "out_dir", "components", "nets"],
        },
    },
    {
        "name": "proteus_diagnose_project",
        "description": "反向读取任意现有的 Proteus .pdsprj 工程文件（ROOT.DSN / ROOT.CDB），提取全部元件坐标、导线路径与底层引脚指针，自动排查「视觉假连线/虚接」、「关键控制端悬空」、「LED正负极接反/数码管高低位颠倒」、「输出冲突/电源短路」，并输出带红圈高亮标注的诊断图。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pdsprj_path": {
                    "type": "string",
                    "description": "待检查的 .pdsprj 工程文件绝对路径",
                },
                "out_annotated_png": {
                    "type": "string",
                    "description": "可选：输出带红圈高亮错误标注的 PNG 路径",
                },
            },
            "required": ["pdsprj_path"],
        },
    },
]


def handle_tool_call(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    scanner = get_scanner()
    if name == "proteus_search_devices":
        q = str(args.get("query", "")).strip().upper()
        limit = int(args.get("limit", 25))
        matches = [
            {"device": dev, "library": lib}
            for dev, lib in sorted(scanner._name_to_lib.items())
            if q in dev and not dev.startswith("[")
        ][:limit]
        return {"count": len(matches), "matches": matches}

    if name == "proteus_inspect_device":
        dev = str(args["device"])
        fp = scanner.scan_device(dev)
        return fp.to_dict()

    if name == "proteus_build_circuit":
        tag = str(args["tag"])
        title = str(args.get("title", tag))
        out_dir = Path(str(args["out_dir"]))
        sim_seconds = float(args.get("sim_seconds", 2.2))

        sch = Schematic(title, scanner=scanner)
        for comp in args.get("components", []):
            sch.add(
                ref=str(comp["ref"]),
                device=str(comp["device"]),
                part=str(comp.get("part", "A")),
                properties=comp.get("properties"),
            )
        for net_eps in args.get("nets", []):
            if len(net_eps) >= 2:
                sch.connect(*[str(e) for e in net_eps])
        for pwr_ep in args.get("power_pins", []):
            sch.tie_power(str(pwr_ep))
        for gnd_ep in args.get("ground_pins", []):
            sch.tie_ground(str(gnd_ep))

        art = sch.build_and_verify(out_dir=out_dir, tag=tag, sim_seconds=sim_seconds)
        return {
            "ok": True,
            "tag": tag,
            "pdsprj": str(art.pdsprj_path),
            "sdf": str(art.sdf_path),
            "png": str(art.png_path),
            "png_size": list(art.png_size),
            "sdf_matched": art.sdf_result.matched,
            "sdf_summary": art.sdf_result.summary_line,
            "erc_errors": art.erc_errors,
            "elapsed_sec": art.elapsed_sec,
        }

    if name == "proteus_diagnose_project":
        pdsprj_path = str(args["pdsprj_path"])
        out_png = args.get("out_annotated_png")
        inspector = ProteusProjectInspector(scanner=scanner)
        report = inspector.inspect_pdsprj(
            pdsprj_path=pdsprj_path,
            out_annotated_png=out_png,
        )
        return report.to_dict()

    raise ValueError(f"未知的 MCP 工具: {name}")


def main() -> None:
    """运行标准 MCP stdio JSON-RPC 2.0 事件循环。"""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue

        msg_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "initialize":
            resp = {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "proteus-auto-mcp", "version": "0.1.0"},
                },
            }
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            resp = {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {"tools": TOOLS_SCHEMA},
            }
        elif method == "tools/call":
            t_name = params.get("name", "")
            t_args = params.get("arguments") or {}
            try:
                out = handle_tool_call(t_name, t_args)
                resp = {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=2)}],
                        "isError": False,
                    },
                }
            except Exception as exc:
                resp = {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    },
                }
        else:
            if msg_id is None:
                continue
            resp = {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }

        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
