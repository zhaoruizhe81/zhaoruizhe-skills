"""从外部规划和重放结果生成交付件，独立解压复核后才发布。"""
from __future__ import annotations

import csv
from datetime import datetime
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile

import pkt_image
from pkt_core.errors import PacketTracerError
from . import build, plan as planning, verify


_MAX_BYTES = 96 * 1024 * 1024
_INPUT_ERRORS = (OSError, KeyError, TypeError, PacketTracerError, ET.ParseError, zipfile.BadZipFile, zipfile.LargeZipFile)
_HASH = re.compile(r'[0-9a-f]{64}')
_PUBLIC_IOS = re.compile(
    r'(?:no )?(?:hostname|interface|vlan|name|shutdown|switchport|spanning-tree|encapsulation|'
    r'clock rate|speed|duplex|router|router-id|eigrp router-id|passive-interface|version|auto-summary|'
    r'network|default-router|dns-server|access-list|permit|deny|ipv6 (?:address|route|unicast-routing)|'
    r'ip (?:address|routing|route|dhcp|access-list|access-group|nat|helper-address|default-gateway|domain-lookup))'
    r'(?: [a-z0-9_.,:/-]+)*|!|exit|end', re.I | re.ASCII)
_PRIVATE = re.compile(r'\b(?:secret|pass(?:word|phrase|wd)?|credential\w*|username|community|auth\w*|token|psk|key\w*|'
                      r'private|crypto|remark|radius|tacacs|snmp)\b|://|\.\./|//', re.I)


def _review(plan, run_dir):
    from .live import review
    return review(plan, run_dir)


def _blocked(reason, status='FAIL'):
    return {'ok': False, 'status': status, 'delivery_ready': False, 'reason': reason}


def _json(data):
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2) + '\n').encode()


def _config(lines):
    # 只保留编译器常用的网络命令。自由注释、口令、认证材料和未知命令全部隐藏。
    public = []
    for line in lines:
        command = ' '.join(line.split())
        if _PUBLIC_IOS.fullmatch(command) and not _PRIVATE.search(command):
            public.append((' ' if line.startswith((' ', '\t')) else '') + command)
        else:
            public.append('! [redacted]')
    return ('\r\n'.join(public) + '\r\n').encode()


def _addresses(plan):
    text = io.StringIO(newline='')
    writer = csv.DictWriter(text, ['device', 'port', 'ip', 'gateway', 'dns', 'ipv6', 'gateway6'])
    writer.writeheader()
    for row in planning.address_rows(plan):
        if any(not re.fullmatch(r'[A-Za-z0-9_:][A-Za-z0-9_./: -]*', value) or '//' in value
               for value in row.values() if value):
            raise ValueError('地址表含异常字段')
        writer.writerow(row)
    return text.getvalue().encode('utf-8-sig')


def _attachment(root, name, remaining):
    if not isinstance(name, str) or '\\' in name or ':' in name or '\0' in name:
        raise ValueError('证据需要本轮目录中的相对路径')
    path = root
    for part in name.split('/'):
        if not part or part.startswith('.') or part.endswith(('.', ' ')) or part.lower() in ('debug', 'logs'):
            raise ValueError('证据路径含空段、跳转或内部目录')
        path = path / part
        if path.is_symlink():
            raise ValueError('证据路径含链接')
    if not path.is_file() or not path.resolve().is_relative_to(root):
        raise ValueError('证据缺失或指向外部文件')
    metadata = path.stat()
    if metadata.st_nlink != 1:
        raise ValueError('证据文件含硬链接')
    size = metadata.st_size
    if not 0 < size <= remaining:
        raise ValueError('证据为空或交付包超过容量限制')
    with path.open('rb') as source:
        data = source.read(size + 1)
    if len(data) != size:
        raise ValueError('读取期间证据大小变化')
    if name != 'saved.pkt':
        if (path.suffix.lower() != '.png' or not data.startswith(b'\x89PNG\r\n\x1a\n') or
                int.from_bytes(data[16:20], 'big') * int.from_bytes(data[20:24], 'big') > 40_000_000):
            raise ValueError('截图需要有效的 PNG，最多 4000 万像素')
        pkt_image.decoded_size(io.BytesIO(data))
    return data


def _rounds(plan, review, shot):
    phases = [r['phase'] for r in review['rounds']]
    if phases not in (['first', 'reopen'], ['first', 'reopen', 'cycle']):
        raise ValueError('缺少首次或重开记录，或轮次顺序异常')
    flows = {f['id']: f for f in plan['flows']}
    if not flows:
        raise ValueError('交付规划缺少验收用例')
    result = []
    for record in review['rounds']:
        phase, version, stamp = record['phase'], record['version'], record['captured_at']
        if not re.fullmatch(re.escape(plan['target']) + r'\.[0-9]+', version):
            raise ValueError(f'{phase} 实测版本不符')
        if not re.fullmatch(r'[0-9-]+[T ][0-9:.+-]+Z?', stamp):
            raise ValueError(f'{phase} 采集时间无效')
        datetime.fromisoformat(re.sub(r'(\.\d{6})\d(?=Z$|[+-]\d\d:\d\d$)', r'\1', stamp).replace('Z', '+00:00'))
        digest = record['packet_sha256']
        if not _HASH.fullmatch(digest) or (phase != 'first' and digest != review['sha256']):
            raise ValueError(f'{phase} 工程哈希不符')
        rows = record['rows']
        if len(rows) != len(flows) or {row['id'] for row in rows} != flows.keys():
            raise ValueError(f'{phase} 用例缺失、重复或冒名')
        summary = []
        for index, row in enumerate(rows, 1):
            flow = flows[row['id']]
            if row['status'] != 'PASS' or any(row[k] != flow[k] for k in ('src', 'dst', 'protocol', 'expect')):
                raise ValueError(f"{phase} 用例 {flow['id']} 未通过或与规划不符")
            sent, received = row['sent'], row['received']
            if sent is not None or received is not None or flow['protocol'] in ('icmp', 'icmp6'):
                if type(sent) is not int or type(received) is not int or not 0 <= received <= sent or not sent:
                    raise ValueError(f'{phase} 收发统计异常')
                if flow['protocol'] in ('icmp', 'icmp6') and received != (sent if flow['expect'] == 'allow' else 0):
                    raise ValueError(f'{phase} 收发统计与通过结论矛盾')
            if not isinstance(row['reason'], str) or not row['reason'].strip():
                raise ValueError(f'{phase} 缺少验收判据')
            # 不复制自由文本 reason、命令、原始日志及采证路径。
            image = shot(row['screenshot'], f'{phase}/case-{index:03}.png')
            details = {k: row[k] for k in ('target', 'lease', 'gateway', 'attempts', 'controls') if k in row}
            if 'acl' in row:
                details['acl'] = {k: row['acl'][k] for k in ('device', 'name', 'sequence', 'before', 'after')}
            summary.append(dict(flow, status='PASS', sent=sent, received=received, screenshot=image, **details))
        result.append(dict(phase=phase, version=version, captured_at=stamp, packet_sha256=digest,
                           topology=shot(record['topology'], f'{phase}/topology.png'), rows=summary))
    return result


def _archive(files):
    # 固定顺序、时间、权限和存储方式，跨平台复算时连额外字段、注释和尾随数据也可核对。
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', allowZip64=False) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, files[name], compress_type=zipfile.ZIP_STORED)
    if buffer.tell() > _MAX_BYTES:
        raise ValueError('交付包超过 96 MiB')
    return buffer.getvalue()


def _expected(plan, run_dir):
    root = Path(run_dir)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('需要独立的实机运行目录')
    if planning.expand(plan) != plan:
        raise ValueError('需要已展开的原始规划')
    review = _review(plan, root)
    if not isinstance(review, dict):
        raise ValueError('实机复判结果缺失')
    if review.get('ok') is not True or review.get('delivery_ready') is not True or review.get('status') != 'PASS':
        status = 'FAIL' if review.get('status') == 'FAIL' else 'UNKNOWN'
        reason = review.get('reason') or '实机证据复判未就绪，请核对每轮用例、截图和回存件'
        result = _blocked(reason, status)
        result['pending'] = [dict(phase=r['phase'], id=row['id'], status=row['status'])
                             for r in review.get('rounds', []) for row in r['rows'] if row['status'] != 'PASS']
        return None, result
    if review.get('target') != plan['target'] or review.get('packet') != 'saved.pkt':
        raise ValueError('复判的版本或回存件名称不符')
    root = root.resolve()
    packet = _attachment(root, 'saved.pkt', _MAX_BYTES)
    if sha256(packet).hexdigest() != review.get('sha256'):
        raise ValueError('回存件与复判哈希不符')
    files = {'saved.pkt': packet, 'addresses.csv': _addresses(plan)}
    for device in plan['devices']:
        if 'ios' in device:
            for field, suffix in (('ios', '.cfg'), ('startup', '.startup.cfg')):
                files[f"configs/{device['id']}{suffix}"] = _config(device[field])
    remaining = _MAX_BYTES - sum(map(len, files.values()))

    def shot(source, destination):
        nonlocal remaining
        if source == 'saved.pkt' or remaining <= 0:
            raise ValueError('截图路径或大小异常')
        name = 'screenshots/' + destination
        files[name] = _attachment(root, source, remaining)
        remaining -= len(files[name])
        return name

    rounds = _rounds(plan, review, shot)
    target = plan['target']
    files['README.txt'] = (
        f"{plan['id']}  |  Cisco Packet Tracer {target}\r\n\r\n"
        f"解压整个目录，在 Packet Tracer {rounds[0]['version']} 中直接打开 saved.pkt。\r\n"
        "待链路收敛后，按 report.json 的源、目标和协议逐项复测。每轮的拓扑和用例截图见 screenshots。\r\n"
        "addresses.csv 列出规划地址，dhcp 表示动态取址。配置已在工程内生效，无需导入。\r\n"
        "configs 中的运行与启动配置仅供核对，认证信息及未识别命令已隐藏。原生工程和截图请按实验资料保管。\r\n"
        "manifest.json 按相对路径列出各交付文件的 SHA-256。\r\n").encode('utf-8-sig')
    files['report.json'] = _json(dict(schema=1, id=plan['id'], target=target, status='PASS', rounds=rounds))
    plan_hash = sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    hashes = {name: sha256(data).hexdigest() for name, data in files.items()}
    files['manifest.json'] = _json(dict(schema=1, target=target, plan_sha256=plan_hash,
                                        packet='saved.pkt', files=hashes))
    payload = _archive(files)
    return payload, dict(ok=True, status='PASS', delivery_ready=True, target=target, files=len(files),
                         packet_sha256=hashes['saved.pkt'], sha256=sha256(payload).hexdigest())


def _zip_path(path):
    path = Path(path)
    if path.suffix.lower() != '.zip' or path.is_symlink():
        raise ValueError('交付包需为独立的 .zip 文件')
    planning._identifier(path.stem, 'ZIP 文件名')
    return path


def check_package(path: Path, plan: dict, run_dir: Path) -> dict:
    """先比对重建的完整字节流，再对已核实的 ZIP 解压、逐件复算并回读原生文件。"""
    path = _zip_path(path)
    if not path.is_file():
        raise ValueError('交付包不存在')
    try:
        expected, result = _expected(plan, run_dir)
        if expected is None:
            return result
        # 在 ZipFile 接触输入前限制读取量并核对全包，阻止路径别名、外链、压缩炸弹和伪造清单。
        with path.open('rb') as stream:
            data = stream.read(len(expected) + 1)
        if data != expected:
            return _blocked('交付包文件、清单或 ZIP 结构与原始规划和实机证据不符')
        with tempfile.TemporaryDirectory(prefix='.unpack-') as tmp, zipfile.ZipFile(io.BytesIO(data)) as archive:
            root = Path(tmp)
            for name in archive.namelist():
                dst = root / name
                dst.parent.mkdir(parents=True, exist_ok=True)
                with dst.open('xb') as output:
                    output.write(archive.read(name))
            hashes = planning.read_json(root / 'manifest.json')['files']
            if set(archive.namelist()) != set(hashes) | {'manifest.json'}:
                return _blocked('交付包清单与文件集合不符')
            for name, digest in hashes.items():
                if build.digest(root / name) != digest:
                    return _blocked(f'解压后哈希不符 {name}')
            report = verify.verify(plan, root / 'saved.pkt', resaved=True)
            if not report['ok'] or report['sha256'] != result['packet_sha256']:
                return _blocked('解压后的回存工程未通过原生回读')
    except _INPUT_ERRORS as exc:
        raise ValueError('交付包或复判资料缺失、格式无效或读取失败') from exc
    return dict(result, path=str(path))


def package(plan: dict, run_dir: Path, output: Path) -> dict:
    """只发布独立复核通过的新 ZIP。发布过程中同名文件先到也保留原件。"""
    output = _zip_path(output)
    if output.exists():
        raise ValueError(f'交付包已存在 {output}')
    try:
        data, result = _expected(plan, run_dir)
        if data is None:
            return result
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.delivery-', dir=output.parent) as tmp:
            staged = Path(tmp) / output.name
            staged.write_bytes(data)
            del data
            checked = check_package(staged, plan, run_dir)
            if not checked['ok']:
                return checked
            os.link(staged, output)
    except _INPUT_ERRORS as exc:
        raise ValueError('交付资料缺失、格式无效或发布失败') from exc
    return dict(result, output=str(output))
