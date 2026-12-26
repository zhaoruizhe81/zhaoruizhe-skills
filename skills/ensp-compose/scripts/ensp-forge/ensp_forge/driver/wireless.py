"""核对实际交付的 AC 启动文件和 AC6005 终端表。"""
from collections import Counter
from hashlib import sha256
from ipaddress import IPv4Address, IPv4Interface
from pathlib import Path
import re
from uuid import UUID
from zipfile import ZipFile

from .console import config_name_matches


def verify_archive(root, entry, check, startup, current, descriptions=None):
    if entry.model != 'AC6005' or str(UUID(entry.dev_id)).lower() != entry.dev_id.lower():
        raise ValueError('AC 机型或 UUID 不符')
    for prefix in ('startup', 'next startup'):
        label = prefix + ' saved-configuration file:'
        paths = [line[len(label):].strip() for raw in startup.splitlines()
                 if (line := ' '.join(raw.lower().split())).startswith(label)]
        if paths != ['sdcard:/vrpcfg.zip']:
            raise ValueError('启动路径不是 sdcard:/vrpcfg.zip')
    if not config_name_matches(current, check.expect, 'display current-configuration | include sysname'):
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


def check_counts(stations, vaps, aps=None):
    """Compare whole AC snapshots, including clients outside the plan."""
    by_radio, by_ap, bands = Counter(), Counter(), Counter()
    for line in stations.splitlines():
        row = line.strip().split(None, 10)
        if not row or not re.fullmatch(r'[0-9a-f]{4}(?:-[0-9a-f]{4}){2}', row[0], re.I):
            continue
        if len(row) != 11 or {'0/1': '2.4G', '1/1': '5G'}.get(row[3]) != row[4]:
            raise ValueError('STA 射频、WLAN 与频段不符')
        by_radio[row[1], row[2], row[3], row[10]] += 1
        by_ap[row[1], row[2]] += 1
        bands[row[4]] += 1
    for total, low, high in re.findall(r'(?m)^\s*Total:\s*(\d+)\s+2\.4G:\s*(\d+)\s+5G:\s*(\d+)', stations):
        if (int(total), int(low), int(high)) != (sum(bands.values()), bands['2.4G'], bands['5G']):
            raise ValueError('STA 表频段汇总与明细不符')
    for table, counts in ((vaps, by_radio), (aps, by_ap)):
        if table is None:
            continue
        observed = {}
        for line in table.splitlines():
            row = line.strip().split(None, 8)
            if not row or not row[0].isdigit():
                continue
            if len(row) != 9 or not row[7].isdecimal():
                raise ValueError('AP 或 VAP 终端数缺失')
            key = ((row[0], row[1], row[2]+'/'+row[3], row[8]) if counts is by_radio else (row[0], row[2]))
            if key in observed:
                raise ValueError('AP 或 VAP 表重复')
            observed[key] = int(row[7])
        if not observed or Counter(observed) != counts:
            raise ValueError('AP、VAP 与 STA 表终端数不一致')


def station_row(output, mac):
    rows = [line.strip().split(None, 10) for line in output.splitlines() if line.strip()]
    matches = [r for r in rows if r[0].lower() == mac]
    if len(matches) != 1 or len(matches[0]) != 11:
        raise ValueError('未找到唯一 STA 关联')
    row = matches[0]
    if sum(len(r) >= 10 and r[9] == row[9] for r in rows) != 1:
        raise ValueError('AC 终端表中有多个 STA 使用同一地址')
    return row


def station_ip(check, output):
    mac, vlan, cidr, ssid = check.expect.split(' ', 3)
    row = station_row(output, mac)
    if row[2] not in check.ap_names or row[8] != vlan or row[10] != ssid:
        raise ValueError('STA 所属 AP、VLAN 或 SSID 不符')
    radio, _, wlan = row[3].partition('/')
    ids = dict(getattr(check, 'ap_ids', ()))
    if (wlan != '1' or {'0': '2.4G', '1': '5G'}.get(radio) != row[4] or (ids and (ids.get(row[2]) != row[1]
            or (row[2], radio) not in check.radios))):
        raise ValueError('STA 的 AP ID、射频或 WLAN 编号不符')
    ip, gateway = IPv4Address(row[9]), IPv4Interface(cidr)
    if ip not in gateway.network or ip in (gateway.ip, gateway.network.network_address, gateway.network.broadcast_address):
        raise ValueError('STA 地址无效')
    for span in getattr(check, 'required', ()):
        addrs = span.split()
        if not addrs or IPv4Address(addrs[0]) <= ip <= IPv4Address(addrs[-1]):
            raise ValueError('STA 地址已占用或位于排除范围')
    return str(ip)
