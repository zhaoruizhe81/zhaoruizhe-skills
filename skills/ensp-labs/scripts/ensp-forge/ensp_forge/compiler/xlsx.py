"""IP / VLAN 规划表（.xlsx）。

交付物要求：网段、网关、VLAN、DHCP 范围、对应部门，一表说清。
数据全部从 planning 派生，和 .topo 与配置同源 —— 表格和实际配置不可能对不上。
"""

from __future__ import annotations

import ipaddress
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..lib.models import get_spec
from ..spec.model import Planning
from .config import _svi_cidr, _v6_gateway, gateway_label

HEAD_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FONT = Font(color="FFFFFF", bold=True, size=11)
TITLE_FONT = Font(bold=True, size=14, color="1F3864")
BAND_FILL = PatternFill("solid", fgColor="EDF2F9")
THIN = Side(style="thin", color="B4C6E7")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def write(p: Planning, path: str | Path) -> Path:
    wb = Workbook()
    wb.remove(wb.active)

    _sheet_plan(wb, p)
    _sheet_devices(wb, p)
    _sheet_links(wb, p)
    _sheet_vlan_ports(wb, p)

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


# ───────────────────────────── 主表 ─────────────────────────────
def _sheet_plan(wb: Workbook, p: Planning) -> None:
    ws = wb.create_sheet("IP-VLAN 规划")
    ws["A1"] = f"{p.name} — IP / VLAN 规划表"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:J1")
    ws.row_dimensions[1].height = 26

    ws["A2"] = f"场景 {p.scenario} ｜ {len(p.devices)} 台设备 ｜ {len(p.vlans)} 个 VLAN ｜ 表内地址与 eNSP 配置一一对应"
    ws["A2"].font = Font(size=9, italic=True, color="595959")
    ws.merge_cells("A2:J2")

    headers = ["站点", "VLAN", "名称", "对应部门", "网段", "掩码", "网关地址",
               "DHCP 范围", "DHCP", "用途说明"]
    _write_header(ws, 4, headers)

    row = 5
    band = False
    for site in p.sites:
        for vid, cidr in sorted(site.vlans.items(), key=lambda kv: int(kv[0])):
            net = ipaddress.ip_network(cidr, strict=False)
            vlan = next((v for v in p.vlans if v.id == int(vid)), None)
            gw = gateway_label(p, site.code, int(vid))
            dhcp_range = _dhcp_pool(p, site.code, int(vid))

            values = [
                f"{site.code}（{site.name}）" if site.name else site.code,
                int(vid),
                vlan.name if vlan else "—",
                vlan.dept if vlan else "—",
                str(net.network_address),
                str(net.netmask),
                str(gw),
                dhcp_range or '—',
                "是" if dhcp_range else "否",
                vlan.purpose if vlan else "",
            ]
            _write_row(ws, row, values, band)
            if dhcp_range:
                ws.cell(row, 8).alignment = Alignment(wrap_text=True, vertical='center')
                ws.row_dimensions[row].height = 18 * (1 + (len(dhcp_range.splitlines()[1]) + 35) // 36)
            band = not band
            row += 1

    widths = [22, 7, 9, 14, 16, 16, 16, 46, 7, 42]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A5"

    # 管理 / 互联等不在站点表里的网段单独补一段
    extras = _extra_nets(p)
    if extras:
        row += 1
        ws.cell(row=row, column=1, value="互联与其余网段").font = Font(bold=True, size=11)
        row += 1
        for name, cidr, note in extras:
            net = ipaddress.ip_network(cidr, strict=False)
            ws.cell(row=row, column=1, value="—")
            ws.cell(row=row, column=5, value=str(net.network_address))
            ws.cell(row=row, column=6, value=str(net.netmask))
            ws.cell(row=row, column=10, value=f"{name}：{note}")
            row += 1


def _sheet_devices(wb: Workbook, p: Planning) -> None:
    ws = wb.create_sheet("设备清单")
    _write_header(ws, 1, ["设备名", "机型", "角色", "站点", "管理/互联地址", "配置方式"])
    row, band = 2, False
    for d in p.devices:
        addrs = []
        for svi in d.svis:
            cidr = svi.ip or _svi_cidr(p, svi.site, svi.vlan)
            addrs.append(f"Vlanif{svi.vlan} {cidr}")
        for pt in d.ports:
            if pt.ip:
                addrs.append(f"{pt.port} {pt.ip}")
        for si in d.subinterfaces:
            if si.ipv6_only:
                cidr = si.ipv6 or _v6_gateway(p, si.site, si.vlan)
            else:
                cidr = si.ip or _svi_cidr(p, si.site, si.vlan)
            addrs.append(f"{si.port}.{si.vlan} {cidr}")
        category = get_spec(d.model).category
        method = {'ap': 'AC 下发', 'terminal': '终端参数' if d.terminal else '终端默认值'}.get(category, 'VRP 脚本')
        _write_row(ws, row, [d.name, d.model, d.role, d.site or "—",
                             "\n".join(addrs) or "—", method],
                   band)
        ws.cell(row, 5).alignment = Alignment(wrap_text=True, vertical='center')
        ws.row_dimensions[row].height = 18 * max(1, len(addrs))
        band = not band
        row += 1
    for i, w in enumerate([20, 10, 26, 8, 46, 20], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def _sheet_links(wb: Workbook, p: Planning) -> None:
    ws = wb.create_sheet("链路连接")
    _write_header(ws, 1, ["序号", "A 端设备", "A 端接口", "B 端设备", "B 端接口", "介质"])
    row, band = 2, False
    for i, ln in enumerate(p.links, start=1):
        _write_row(ws, row, [i, ln.a, ln.a_port, ln.b, ln.b_port, ln.media], band)
        band = not band
        row += 1
    for i, w in enumerate([7, 18, 26, 18, 26, 10], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def _sheet_vlan_ports(wb: Workbook, p: Planning) -> None:
    """每台交换机上「哪个口属于哪个 VLAN」，答辩时最常被追问。"""
    ws = wb.create_sheet("端口归属")
    _write_header(ws, 1, ["设备", "接口", "链路类型", "VLAN / 放通", "说明"])
    row, band = 2, False
    for d in p.devices:
        for pt in d.ports:
            if pt.type == "access":
                setting = f"VLAN {pt.vlan}"
            elif pt.type in ("trunk", "hybrid"):
                setting = "放通 " + ", ".join(str(v) for v in sorted(pt.allow))
                if pt.pvid:
                    setting += f"（PVID {pt.pvid}）"
            elif pt.type == "routed":
                setting = pt.ip or ""
            else:
                setting = "未使用"
            _write_row(ws, row, [d.name, pt.port, pt.type, setting, pt.desc or ""], band)
            band = not band
            row += 1
    for i, w in enumerate([18, 26, 12, 34, 24], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


# ───────────────────────────── 样式工具 ─────────────────────────────
def _write_header(ws, row: int, headers: list[str]) -> None:
    for col, text in enumerate(headers, start=1):
        c = ws.cell(row=row, column=col, value=text)
        c.fill = HEAD_FILL
        c.font = HEAD_FONT
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = BORDER
    ws.row_dimensions[row].height = 22


def _write_row(ws, row: int, values: list, band: bool) -> None:
    for col, v in enumerate(values, start=1):
        c = ws.cell(row=row, column=col, value=v)
        c.border = BORDER
        c.alignment = Alignment(vertical="center",
                                horizontal="center" if col in (2, 6, 9) else "left",
                                wrap_text=col == 10)
        if band:
            c.fill = BAND_FILL


# ───────────────────────────── 查询 ─────────────────────────────
def _dhcp_pool(p: Planning, site: str, vid: int) -> str:
    """按 VRP 的接口地址池展示可用主机范围及排除项。"""
    for d in p.devices:
        if not d.dhcp_enable:
            continue
        for iface in (*d.svis, *d.subinterfaces):
            if not iface.dhcp or iface.vlan != vid or (iface.site or d.site) != site:
                continue
            addr = ipaddress.IPv4Interface(iface.ip or _svi_cidr(p, site, vid))
            net = addr.network
            excluded = [str(addr.ip), *getattr(iface, 'dhcp_exclude', [])]
            return f'{net[1]} – {net[-2]}\n排除 ' + '、'.join(excluded)
    return ''


def _extra_nets(p: Planning) -> list[tuple[str, str, str]]:
    """站点表之外的网段：VLAN 互联、WAN、DMZ。"""
    out = []
    planned = {ipaddress.ip_network(cidr, strict=False) for s in p.sites for cidr in s.vlans.values()}
    seen = set()
    for d in p.devices:
        for svi in d.svis:
            if svi.ip and svi.ip not in seen:
                net = ipaddress.ip_interface(svi.ip).network
                if net in planned:
                    continue
                out.append((f"VLAN {svi.vlan}", str(net), f"{d.name} Vlanif{svi.vlan}"))
                seen.add(svi.ip)
        for pt in d.ports:
            if pt.type == "routed" and pt.ip and pt.ip not in seen:
                net = ipaddress.ip_interface(pt.ip).network
                if net in planned:
                    continue
                out.append((pt.desc or pt.port, str(net), f"{d.name} {pt.port}"))
                seen.add(pt.ip)
    return out
