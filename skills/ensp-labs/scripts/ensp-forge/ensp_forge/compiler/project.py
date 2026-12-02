"""工程打包：把拓扑、配置、说明整理成可直接交付的目录。"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from ..lib.serializer import RenderOptions
from ..spec.model import Planning
from . import drawio as drawio_mod
from . import xlsx as xlsx_mod
from .config import ManualNote, compile_all
from .topo import write_topo


@dataclass
class BuildResult:
    root: Path
    topo: Path
    configs: list[Path]
    notes: list[ManualNote]
    readme: Path
    xlsx: Path | None = None
    drawio: Path | None = None


def build(p: Planning, outdir: str | Path, opt: RenderOptions | None = None) -> BuildResult:
    root = Path(outdir)
    cfgdir = root / "configs"
    if root.exists():
        # 只清自己产出的子目录，不动用户的其它文件
        for sub in (cfgdir,):
            if sub.exists():
                shutil.rmtree(sub)
    cfgdir.mkdir(parents=True, exist_ok=True)

    topo_path = root / f"{_slug(p.name)}.topo"
    topo_path = Path(write_topo(p, str(topo_path), opt))

    cfgs, notes = compile_all(p)
    written: list[Path] = []
    for c in cfgs:
        path = cfgdir / c.filename
        path.write_text(c.text, encoding="utf-8")
        written.append(path)

    readme = root / "README.md"
    readme.write_text(_readme(p, cfgs, notes), encoding="utf-8")

    xlsx_path = root / f"{_slug(p.name)}-规划表.xlsx"
    xlsx_mod.write(p, xlsx_path)

    drawio_path = root / f"{_slug(p.name)}-拓扑图.drawio"
    drawio_mod.write(p, drawio_path)

    return BuildResult(root=root, topo=topo_path, configs=written, notes=notes,
                       readme=readme, xlsx=xlsx_path, drawio=drawio_path)


def _slug(name: str) -> str:
    keep = [c if (c.isalnum() or c in "-_") else "_" for c in name]
    return "".join(keep).strip("_") or "topology"


def _readme(p: Planning, cfgs, notes: list[ManualNote]) -> str:
    lines = [
        f"# {p.name}",
        "",
        f"场景 {p.scenario} ｜ 共 {len(p.devices)} 台设备 ｜ {len(p.vlans)} 个 VLAN",
        "",
        p.description,
        "",
        "## 打开方式",
        "",
        f"1. 用 eNSP 打开 `{_slug(p.name)}.topo`",
        "2. 逐台启动设备",
        "3. 按 `configs/` 下的文件逐个下发（或用 `ensp-forge push` 自动下发）",
        "",
        "## 设备清单",
        "",
        "| 设备 | 机型 | 角色 | 站点 |",
        "|---|---|---|---|",
    ]
    for d in p.devices:
        lines.append(f"| {d.name} | {d.model} | {d.role} | {d.site or '—'} |")

    lines += ["", "## VLAN 规划", "", "| VLAN | 名称 | 用途 | 隔离 |", "|---|---|---|---|"]
    for v in p.vlans:
        lines.append(f"| {v.id} | {v.name} | {v.purpose or v.dept} | {'是' if v.isolated else ''} |")

    lines += ["", "## 站点网段", ""]
    for s in p.sites:
        lines.append(f"### {s.code} — {s.name}")
        lines.append("")
        lines.append("| VLAN | 网段 | 网关 |")
        lines.append("|---|---|---|")
        for vid, cidr in sorted(s.vlans.items(), key=lambda kv: int(kv[0])):
            import ipaddress
            net = ipaddress.ip_network(cidr, strict=False)
            gw = ipaddress.ip_address(int(net.network_address) + s.gateway_host)
            lines.append(f"| {vid} | {cidr} | {gw} |")
        lines.append("")

    if notes:
        lines += ["## 需要手工配置的设备", "",
                  "这些设备在 eNSP 里没有命令行，双击打开图形界面填写：", ""]
        for n in notes:
            lines.append(f"### {n.device}（{n.model}）")
            for ln in n.lines:
                lines.append(f"- {ln}")
            lines.append("")

    lines += ["## 配置文件", ""]
    for c in cfgs:
        lines.append(f"- `configs/{c.filename}` — {c.role or c.model}")
    lines.append("")
    return "\n".join(lines)
