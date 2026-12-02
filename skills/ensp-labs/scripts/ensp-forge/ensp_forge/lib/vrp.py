"""VRP 命令拼装与地址换算。"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field


# ───────────────────────────── 地址工具 ─────────────────────────────
def split_cidr(cidr: str) -> tuple[str, str]:
    """"192.168.10.254/24" → ("192.168.10.254", "255.255.255.0")"""
    iface = ipaddress.ip_interface(cidr)
    return str(iface.ip), str(iface.netmask)


def network_of(cidr: str) -> ipaddress.IPv4Network:
    return ipaddress.ip_network(cidr, strict=False)


def wildcard(cidr: str) -> str:
    """ACL / OSPF network 命令要的是反掩码。"""
    net = network_of(cidr)
    return str(net.hostmask)


def net_and_wildcard(cidr: str) -> tuple[str, str]:
    net = network_of(cidr)
    return str(net.network_address), str(net.hostmask)


def gateway_ip(cidr: str, host: int = 254) -> str:
    """取网段内第 host 个可用地址作为网关。"""
    net = network_of(cidr)
    addr = int(net.network_address) + host
    if addr >= int(net.broadcast_address):
        raise ValueError(f"{cidr} 放不下 .{host}")
    return str(ipaddress.IPv4Address(addr))


def assert_fits(cidr: str, ip: str) -> None:
    if ipaddress.ip_address(ip) not in network_of(cidr):
        raise ValueError(f"{ip} 不属于 {cidr}")


# ───────────────────────────── 脚本拼装 ─────────────────────────────
@dataclass
class Script:
    """一台设备的 VRP 脚本。

    分成「段」输出，段之间用 `#` 分隔 —— 这是华为配置文件的惯例，
    也方便人工核对和 diff。

    用 `open()/close()` 维护缩进层级，而不是手写空格：
    OSPF 的 area 是嵌套块，手写迟早会错位。
    """

    device: str
    role: str = ""
    _lines: list[str] = field(default_factory=list)
    _depth: int = 0

    def sep(self, comment: str = "") -> Script:
        self._lines.append("#")
        if comment:
            self._lines.append(f"# {comment}")
            self._lines.append("#")
        return self

    def cmd(self, line: str) -> Script:
        self._lines.append(" " * self._depth + line)
        return self

    def open(self, header: str) -> Script:
        self.cmd(header)
        self._depth += 1
        return self

    def close(self) -> Script:
        if self._depth == 0:
            return self
        self._depth -= 1
        self._lines.append(" " * self._depth + "quit")
        return self

    def close_all(self) -> Script:
        while self._depth:
            self.close()
        return self

    def blank(self) -> Script:
        self._lines.append("")
        return self

    def text(self) -> str:
        self.close_all()
        while self._lines and self._lines[-1] == "":
            self._lines.pop()
        return "\n".join(self._lines) + "\n"
