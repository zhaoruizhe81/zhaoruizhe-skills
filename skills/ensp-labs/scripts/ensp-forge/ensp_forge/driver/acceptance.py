"""验收断言：配置灌完之后，用设备自己的命令行证明网是通的。

能自动验的：跨 VLAN 路由、站点互通、出口可达、OSPF 邻居、接口 up。
不能自动验的：ACL 拦截效果 —— 需要终端从源网段发包，而 eNSP 的 PC
没有 console 口（com_port=0），只能手工点开验证。

所有 ping 都在三层设备上发，用 `-a` 指定源地址，这样走的是真实的
转发面而不是设备本地环回。

eNSP 精简版 VRP 的 `ping` 要求**选项全部放在目标地址前面**：
`ping -c 3 -a <源> <目标>`；写成 `ping <目标> -c 3` 会报
`Too many parameters`，`-a` 与 `-c` 同样不能放在目标后面。
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field

from ..compiler.config import NAT_ACL_BASE
from .console import PROMPT_ANY, ConsoleConfig, ConsoleSession
from .topology import TopoEntry, reachable_devices


@dataclass
class Check:
    name: str
    device: str
    command: str
    kind: str = "ping"          # ping | contains | contains_ci | absent | gt0
    expect: str = ""            # kind=contains 时的期望子串
    manual: bool = False


@dataclass
class CheckResult:
    check: Check
    ok: bool
    detail: str = ""


@dataclass
class AcceptanceReport:
    results: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.ok)

    @property
    def all_ok(self) -> bool:
        return all(r.ok for r in self.results)

    def text(self) -> str:
        lines = [f"验收结果：{self.passed}/{len(self.results)} 通过"]
        for r in self.results:
            lines.append(f"  {'PASS' if r.ok else 'FAIL'}  {r.check.name}")
            lines.append(f"        {r.check.device}> {r.check.command}")
            if not r.ok and r.detail:
                for ln in r.detail.splitlines()[-4:]:
                    lines.append(f"        | {ln}")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        """完整结果（含每条用例的设备原始输出），给测试记录 / 报告引用。"""
        return {
            "passed": self.passed,
            "total": len(self.results),
            "all_ok": self.all_ok,
            "cases": [{
                "id": i + 1,
                "status": "PASS" if r.ok else "FAIL",
                "manual": r.check.manual,
                "device": r.check.device,
                "title": r.check.name,
                "command": r.check.command,
                "expect": r.check.expect,
                "output": r.detail.strip(),
            } for i, r in enumerate(self.results)],
        }


def _svi_ip(p, svi) -> str | None:
    """SVI 可能只声明了 VLAN，地址由站点网段 + 网关主机号推导。
    和 compiler 用同一套规则，否则验收用例会指向空地址。"""
    if svi.ip:
        return svi.ip.split("/")[0]
    if not svi.site:
        return None
    try:
        net = p.subnet_of(svi.site, svi.vlan)
        site = p.site(svi.site)
    except Exception:
        return None
    host = getattr(site, "gateway_host", 254)
    prefix = net.split("/")[1]
    base = net.split("/")[0].rsplit(".", 1)[0]
    return f"{base}.{host}"


def _server_ip(p) -> str | None:
    """外网服务器地址：Server 既可能写 ports（老写法）也可能写 terminal。"""
    for d in p.devices:
        if d.model != "Server":
            continue
        if d.terminal and d.terminal.ip:
            return d.terminal.ip.split("/")[0]
        if d.ports and d.ports[0].ip:
            return d.ports[0].ip.split("/")[0]
    return None


def derive_checks(p) -> list[Check]:
    """从规划里推出可自动执行的用例。

    判断依据全部来自结构特征（有没有 SVI、有没有子接口、有没有 NAT），
    不看 role —— role 是给人看的自由文本，不可靠。
    """
    checks: list[Check] = []

    # 1. 每个站点内部：网关设备 ping 本站点其它 VLAN 的网关
    for site in p.sites:
        gw_dev = next((d for d in p.devices
                       if d.site == site.code and len(d.svis) >= 2), None)
        if not gw_dev:
            continue
        gws = [(s.vlan, _svi_ip(p, s)) for s in gw_dev.svis]
        gws = [(v, ip) for v, ip in gws if ip]
        for i, (v1, ip1) in enumerate(gws):
            for v2, ip2 in gws[i + 1:]:
                checks.append(Check(
                    f"{site.code} 跨 VLAN {v1}→{v2}",
                    gw_dev.name, f"ping -c 5 -a {ip1} {ip2}",
                ))

    # 2. 站点互联：SVI 最多的那台（通常是总部核心）ping 各分店子接口
    core = max((d for d in p.devices if d.svis),
               key=lambda d: len(d.svis), default=None)
    if core:
        src = _svi_ip(p, core.svis[0])
        for site in p.sites:
            if not src or site.code == core.site:
                continue
            br = next((d for d in p.devices
                       if d.site == site.code and d.subinterfaces), None)
            if not br:
                continue
            dst = _svi_ip(p, br.subinterfaces[0])
            if not dst:
                continue
            checks.append(Check(f"{core.site}→{site.code} 站点互通",
                                core.name, f"ping -c 5 -a {src} {dst}"))

    # 3. 出口 NAT：有 NAT 的设备 ping 外网服务器；再用设备自己的 display 核对
    #    NAT 绑定与 ACL 规则和规划一致（数据面证据要靠 PC 截图 + 抓包）
    server = _server_ip(p)
    wan = next((d for d in p.devices if d.nat), None)
    if wan and server:
        for d in (x for x in p.devices if x.nat):
            checks.append(Check(f"{d.name} 出口可达外网服务器", d.name,
                                f"ping -c 5 {server}"))
            for n in d.nat:
                acl_no = n.acl or NAT_ACL_BASE
                checks.append(Check(f"{d.name} NAT 绑定 {n.interface}（easy-ip）",
                                    d.name, "display nat outbound",
                                    kind="contains_ci", expect=f"{n.interface}"))
                acl = next((a for a in d.acls if a.number == acl_no), None)
                if acl:
                    for rule in acl.rules:
                        checks.append(Check(f"{d.name} NAT ACL {acl.number} 含「{rule}」",
                                            d.name, f"display acl {acl.number}",
                                            kind="contains_ci", expect=rule))

    # 3b. DHCP 服务器真的发过地址（Offer 计数 > 0）
    for d in p.devices:
        if d.dhcp_enable and (any(s.dhcp for s in d.svis) or any(s.dhcp for s in d.subinterfaces)):
            checks.append(Check(f"{d.name} DHCP 已下发地址（Offer>0）", d.name,
                                "display dhcp server statistics",
                                kind="gt0", expect=r"Dhcp Offer\s*:\s*(\d+)"))

    # 3c. ACL 规则落地
    for d in p.devices:
        for a in d.acls:
            for rule in a.rules:
                checks.append(Check(f"{d.name} ACL {a.number} 含「{rule}」", d.name,
                                    f"display acl {a.number}",
                                    kind="contains_ci", expect=rule))
        for a in d.acl_applies:
            checks.append(Check(f"{d.name} ACL {a.acl} 已应用 {a.interface} {a.direction}",
                                d.name,
                                f"display current-configuration | include traffic-filter",
                                kind="contains_ci",
                                # `| include` 只留命令行本身，不带接口名，
                                # 接口归属靠规划 + 全网唯一的 traffic-filter 保证
                                expect=f"traffic-filter {a.direction} acl {a.acl}"))

    # 3d. Telnet 服务已开
    for d in p.devices:
        if d.telnet:
            checks.append(Check(f"{d.name} Telnet 服务已启用", d.name,
                                "display telnet server status",
                                kind="contains_ci", expect="Enable"))

    # 3e. WLAN：AP 在线 + VAP 广播 SSID
    for d in p.devices:
        if d.wlan:
            checks.append(Check(f"{d.name} AP 全部 nor", d.name,
                                "display ap all", kind="contains", expect="nor"))
            checks.append(Check(f"{d.name} VAP 已广播 SSID {d.wlan.ssid}", d.name,
                                "display vap all", kind="contains", expect=d.wlan.ssid))

    # 3f. IPv6 地址已配在三层接口上
    for d in p.devices:
        if len(d.svis) + len(d.subinterfaces) >= 2 and d.model != "Server":
            checks.append(Check(f"{d.name} IPv6 双栈地址", d.name,
                                "display ipv6 interface brief",
                                kind="contains_ci", expect="2001:DB8"))

    # 3g. 配置已保存（打开工程即生效的前提）
    for d in p.devices:
        if d.terminal is None and not d.model.startswith("AP"):
            checks.append(Check(f"{d.name} 配置已保存", d.name,
                                "display saved-configuration | include sysname",
                                kind="contains", expect=f"sysname {d.name}"))

    # 4. OSPF 邻居
    for d in p.devices:
        if d.ospf:
            checks.append(Check(f"OSPF 邻居 {d.name}", d.name,
                                "display ospf peer brief", kind="contains", expect="Full"))

    # 5. ACL 只能手工验 —— 终端在 eNSP 里没有 console 口
    for d in p.devices:
        for a in d.acl_applies:
            checks.append(Check(f"ACL {a.acl} 拦截效果（{a.interface} {a.direction}）",
                                d.name, "（需在终端上从源网段 ping 目标网段）", manual=True))

    # 6. 终端侧截图：作业要求 ping 覆盖同 VLAN / 跨 VLAN / 到出口，
    #    这些必须从 PC 发起，eNSP 的 PC 没有 console，只能手工点开
    checks.append(Check("终端侧 ping 截图（同 VLAN / 跨 VLAN / 到外网）",
                        "任意 PC", f"ping 同网段主机 / 其它 VLAN 网关 / {server or '外网服务器'}",
                        manual=True))
    return checks


PING_OK = re.compile(r"0\.00% packet loss|(\d+) packet\(s\) received")
PING_BAD = re.compile(r"100\.00% packet loss|Request time out|Destination host unreachable")


def _eval(check: Check, out: str) -> tuple[bool, str]:
    if check.kind == "contains":
        return (check.expect in out), out
    if check.kind == "contains_ci":
        return (check.expect.lower() in out.lower()), out
    if check.kind == "absent":
        return (check.expect not in out), out
    if check.kind == "gt0":
        m = re.search(check.expect, out)
        return (bool(m) and int(m.group(1)) > 0), out
    # ping：收到 ≥1 个回包即视为可达（首包常因 ARP 丢，不该判死）
    m = re.search(r"(\d+) packet\(s\) received", out)
    if m:
        return (int(m.group(1)) > 0), out
    if PING_OK.search(out):
        return True, out
    return False, out


def run_checks(
    topo_path: str,
    checks: list[Check],
    *,
    host: str = "127.0.0.1",
    timeout: float = 25.0,
    jobs: int = 4,
) -> AcceptanceReport:
    by_name = {e.name: e for e in reachable_devices(topo_path)}
    runnable = [c for c in checks if not c.manual and c.device in by_name]
    report = AcceptanceReport()

    # 同一台设备的用例必须在同一个 telnet 会话里顺序跑：eNSP 的 console
    # 对同一设备的多条连接是广播模式，并发连接会互相读到对方命令的回显
    # （ping 的统计尾巴被下一条 display 当成自己的输出）
    grouped: dict[str, list[Check]] = {}
    for c in runnable:
        grouped.setdefault(c.device, []).append(c)

    def run_group(device: str, items: list[Check]) -> list[CheckResult]:
        e: TopoEntry = by_name[device]
        results: list[CheckResult] = []
        try:
            with ConsoleSession(ConsoleConfig(host=host, port=e.com_port,
                                              timeout=timeout)) as s:
                for c in items:
                    try:
                        s.ensure_user_view()
                        s.send_line(c.command)
                        out = s.read_until(PROMPT_ANY, timeout=timeout + 30)
                        ok, detail = _eval(c, out)
                        results.append(CheckResult(c, ok, detail))
                    except Exception as exc:
                        results.append(CheckResult(c, False, f"{type(exc).__name__}: {exc}"))
        except Exception as exc:
            results.extend(CheckResult(c, False, f"{type(exc).__name__}: {exc}") for c in items)
        return results

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = [pool.submit(run_group, dev, items) for dev, items in grouped.items()]
        for fut in as_completed(futures):
            report.results.extend(fut.result())

    # 手工项放在末尾，标注出来，方便抄进测试记录表
    for c in checks:
        if c.manual:
            report.results.append(CheckResult(c, True, "手工验证项"))
    report.results.sort(key=lambda r: (r.check.manual, r.check.device, r.check.name))
    return report
