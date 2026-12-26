"""eNSP 终端 / AP 的 `settings` 字符串。

`.topo` 里 PC / Server / AP 没有 VRP 配置，全部状态都塞在
`<dev settings="...">` 这一个属性里。本模块只负责字符串拼接，
不含任何规划语义 —— 决定"这台 PC 用不用 DHCP"是 compiler 的事。

格式取自 eNSP 1.3.00.200T 在界面里点"应用"再 Ctrl+S 之后的实测：

- PC：首尾各一个空格，字段之间是**双空格**，字段顺序固定
- Server：单空格、无首空格
- AP：一个前导空格，只有 MAC 与 SN

顺序或空格数错了 eNSP 不报错，只是把整台设备读成默认值，
表现为"打开工程 PC 全是 0.0.0.0"。
"""

from __future__ import annotations

import hashlib
import re

# eNSP 给 PC / Server 随机分配的 MAC 前缀（Realtek OUI），AP 是华为 OUI
MAC_OUI_TERMINAL = "54-89-98"
MAC_OUI_AP = "00-E0-FC"
# 华为 AP 的序列号：210235 是华为的企业编号，总长 20 位
AP_SN_PREFIX = "2102354483"


def mac_issues(devices):
    """Preserve valid customer-assigned addresses, but require unique unicast NICs."""
    fields = {'PC': 'simpc_mac', 'Server': 'eth', 'STA': 'simsta_mac', 'AP6050': 'apMac'}
    seen = {}
    for name, device in devices.items():
        key = fields.get(device['model'])
        if not key:
            continue
        raw = device['settings'].get(key, '')
        mac = raw.replace(':', '-').upper()
        if (not re.fullmatch(r'[0-9a-fA-F]{2}([-:])[0-9a-fA-F]{2}(?:\1[0-9a-fA-F]{2}){4}', raw)
                or int(mac[:2], 16) & 1 or mac == '00-00-00-00-00-00'):
            yield name, key, '需要有效单播 MAC'
        elif mac in seen:
            yield name, key, f'MAC 与 {seen[mac]} 重复'
        else:
            seen[mac] = name


def stable_mac(name: str, oui: str = MAC_OUI_TERMINAL) -> str:
    """设备名 → 确定性 MAC。同一份规划每次生成的 MAC 一样，
    eNSP 里的 DHCP 绑定、STP 端口标识才不会每次打开都变。"""
    digest = hashlib.sha1(f"ensp-forge/mac/{name}".encode()).hexdigest()[:6].upper()
    return f"{oui}-{digest[0:2]}-{digest[2:4]}-{digest[4:6]}"


def ap_mac_vrp(name: str) -> str:
    """AC registration and runtime checks use the AP's topology MAC in VRP notation."""
    mac = stable_mac(name, MAC_OUI_AP).replace('-', '').lower()
    return f'{mac[:4]}-{mac[4:8]}-{mac[8:]}'


def stable_sn(name: str) -> str:
    """设备名 → 确定性的 AP 序列号（20 位）。"""
    tail = hashlib.sha1(f"ensp-forge/sn/{name}".encode()).hexdigest()[:10].upper()
    return f"{AP_SN_PREFIX}{tail}"


def pc_settings(mac: str, dhcp: bool = True,
                ip: str = "0.0.0.0", mask: str = "0.0.0.0", gateway: str = "0.0.0.0",
                dns1: str = "0.0.0.0", dns2: str = "0.0.0.0",
                ipv6: str = "::", ipv6_prefix: int = 128, ipv6_gateway: str = "::",
                dhcpv6: bool = False) -> str:
    """PC 的 settings。`-simpc_dhcp_state` 1=DHCP 0=静态。"""
    return (
        f" -simpc_ip {ip}  -simpc_mask {mask}  -simpc_gateway {gateway}"
        f"  -simpc_mac {mac}"
        f"  -simpc_mc_dstip 0.0.0.0  -simpc_mc_dstmac 00-00-00-00-00-00"
        f"  -simpc_dns1 {dns1}  -simpc_dns2 {dns2}"
        f"  -simpc_ipv6 {ipv6}  -simpc_prefix {ipv6_prefix}"
        f"  -simpc_gatewayv6 {ipv6_gateway}"
        f"  -simpc_dhcp_state {int(dhcp)}  -simpc_dhcpv6_state {int(dhcpv6)}"
        f"  -simpc_dns_auto_state 0  -simpc_igmp_version 1"
        f"  -simpc_group_ip_start 0.0.0.0  -simpc_src_ip_start 0.0.0.0"
        f"  -simpc_group_num 0  -simpc_group_step 0"
        f"  -simpc_src_num 0  -simpc_src_step 0"
        f"  -simpc_type MODE_IS_INCLUDE "
    )


def server_settings(mac: str, ip: str, mask: str, gateway: str,
                    dns: str = "0.0.0.0",
                    ipv6: str = "2000::2", ipv6_gateway: str = "2000::1",
                    ipv6_prefix: int = 64, ipv6_dns: str = "3000::1") -> str:
    """Server 的 settings。Server 没有 DHCP 模式，地址必须显式给。
    v6 三项保留 eNSP 出厂默认值，不在规划里也不影响 IPv4 业务。"""
    return (
        f"-domain 0 -eth {mac} -ipaddr {ip} -ipmask {mask} -gateway {gateway}"
        f" -ipv6addr {ipv6} -ipv6gateway {ipv6_gateway} -prefixlen {ipv6_prefix}"
        f" -ipv4dns {dns} -ipv6dns {ipv6_dns} -dnslist NULL"
    )


def ap_settings(mac: str, sn: str) -> str:
    """AP6050 的 settings：只有 MAC 与 SN，配置由 AC 经 CAPWAP 下发。"""
    return f" -apMac {mac} -apSN {sn}"
