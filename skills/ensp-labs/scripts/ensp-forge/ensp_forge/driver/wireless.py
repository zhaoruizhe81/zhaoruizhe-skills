"""核对实际交付的 AC 启动文件和 AC6005 终端表。"""
from hashlib import sha256
from ipaddress import IPv4Address, IPv4Interface
from pathlib import Path
import re
from uuid import UUID
from zipfile import ZipFile


def verify_archive(root, entry, check, startup, current, descriptions=None):
    if entry.model != 'AC6005' or str(UUID(entry.dev_id)).lower() != entry.dev_id.lower():
        raise ValueError('AC 机型或 UUID 不符')
    for prefix in ('Startup', 'Next startup'):
        if not re.search(rf'^{prefix} saved-configuration file:\s*sdcard:/vrpcfg\.zip$',
                         '\n'.join(x.strip() for x in startup.splitlines()), re.M | re.I):
            raise ValueError('启动路径不是 sdcard:/vrpcfg.zip')
    if [s.strip() for s in current.splitlines() if s.strip().startswith('sysname ')] != [check.expect]:
        raise ValueError('运行设备名不符')
    path = Path(root) / entry.dev_id / 'vrpcfg.zip'
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError('启动文件路径含符号链接')
    with ZipFile(path) as z:
        if z.namelist() != ['vrpcfg.cfg'] or z.infolist()[0].file_size > 8 * 1024 * 1024:
            raise ValueError('AC 启动包结构异常')
        cfg = z.read('vrpcfg.cfg')
    lines = [' '.join(s.split()) for s in cfg.decode('utf-8-sig').splitlines() if s.strip()]
    if not lines or lines[-1] != 'return' or [s for s in lines if s.startswith('sysname ')] != [check.expect]:
        raise ValueError('启动配置不完整或设备名不符')
    if any(line not in lines for line in check.required):
        raise ValueError('启动配置缺少计划的 WLAN 参数')
    if descriptions is not None:
        if not descriptions.strip() or 'Error:' in descriptions:
            raise ValueError('未能核对运行描述')
        def labels(rows):
            return sorted(' '.join(s.split()) for s in rows if s.strip().startswith('description '))
        if labels(lines) != labels(descriptions.splitlines()):
            raise ValueError('启动配置与运行描述不一致，请重新捕获 AC 配置')
    if check.ap_names:
        names = [s[8:] for s in lines if s.startswith('ap-name ')]
        if sorted(names) != sorted(check.ap_names):
            raise ValueError('启动配置 AP 名单不符')
    return f'{entry.dev_id}/vrpcfg.zip vrpcfg.cfg SHA256={sha256(cfg).hexdigest()} {check.expect} AP={len(check.ap_names)}'


def station_ip(check, output):
    mac, vlan, cidr, ssid = check.expect.split(' ', 3)
    rows = [s.strip().split(None, 10) for s in output.splitlines() if s.split() and s.split()[0].lower() == mac]
    if len(rows) != 1 or len(rows[0]) != 11:
        raise ValueError('未找到唯一 STA 关联')
    row = rows[0]
    if row[2] not in check.ap_names or row[8] != vlan or row[10] != ssid:
        raise ValueError('STA 所属 AP、VLAN 或 SSID 不符')
    ip, gateway = IPv4Address(row[9]), IPv4Interface(cidr)
    if ip not in gateway.network or ip in (gateway.ip, gateway.network.network_address, gateway.network.broadcast_address):
        raise ValueError('STA 地址无效')
    return str(ip)
