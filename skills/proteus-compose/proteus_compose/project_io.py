"""完整单根图回读、归档成员保全及固件绑定。调用方负责具体编辑与电气判据。"""

import os
import shutil
from pathlib import Path
from zipfile import ZipFile

from .evidence_io import EvidenceMissing, digest, sha
from .inspection import inspect_members, is_firmware_name, read_archive
from .project_transaction import new_files
from .validation import require


def read_project(path, expected=None):
    """返回详细回读和按原序排列的全部成员。输入缺证与新写副本不完整沿用不同异常。"""
    path = Path(path)
    before = digest(path) if expected is None else expected
    files, members = read_archive(path, full=True)
    data = inspect_members(path, files, members, expected=before)
    if not data['complete']:
        reason = f'工程回读不完整 {path.name}：{data["reason"]}'
        if expected is not None:
            raise EvidenceMissing(reason)
        raise ValueError(reason)
    return data, files


def rows(data):
    return data['components'] + data['generators'] + data['terminals']


def component(data, ref):
    require(isinstance(ref, str) and ref, '位号必须是字符串')
    found = [r for r in rows(data) if r['ref'].casefold() == ref.casefold()]
    require(len(found) == 1, f'位号 {ref!r} 期望 1 个匹配，实际 {len(found)}')
    return found[0]


def member_receipt(original, modified):
    """按源顺序给出同一归档的逐成员摘要和变化标记。"""
    require(list(original) == list(modified), 'ZIP 成员或顺序变化')
    return {name: {'changed': raw != modified[name], 'sourceSha256': sha(raw), 'projectSha256': sha(modified[name])}
            for name, raw in original.items()}


def write_archive(source, target, files):
    """仅允许替换根图与数据库，沿用源归档顺序、注释及每个成员的 ZIP 元数据。"""
    with ZipFile(source) as src, new_files() as create:
        require(src.namelist() == list(files), 'ZIP 成员或顺序变化')
        with create(Path(target)) as stream, ZipFile(stream, 'w') as dest:
            dest.comment = src.comment
            for info in src.infolist():
                name = info.filename
                if name not in ('ROOT.DSN', 'ROOT.CDB'):
                    require(files[name] == src.read(info), f'非目标 ZIP 成员变化 {name}')
                dest.writestr(info, files[name])


def copy_files(sources, stage):
    """将已锁定摘要的 {源路径: SHA-256} 复制为独立文件，返回 {文件名: SHA-256}。"""
    stage = Path(stage)
    require(stage.is_dir() and not stage.is_symlink(), f'副本目录异常 {stage}')
    copied, names = {}, {}
    with new_files() as create:
        for path, signature in sources.items():
            path = Path(path)
            name, dest = path.name, stage / path.name
            require(not path.is_symlink(), f'输入为链接 {path}')
            require(names.setdefault(name.casefold(), (name, signature)) == (name, signature), f'同名文件冲突 {name}')
            if name not in copied:
                require(not os.path.lexists(dest), f'副本路径冲突 {name}')
                with path.open('rb') as src, create(dest) as dst:
                    shutil.copyfileobj(src, dst)
                copied[name] = digest(dest)
            require(copied[name] == signature and not path.is_symlink() and digest(path) == signature,
                    f'复制摘要不符 {name}')
    return copied


def firmware_sources(source, firmware):
    """汇总已找到的相邻固件，共用同一文件的多个 PROGRAM 绑定必须同名同摘要。"""
    sources = {}
    for item in firmware:
        if item['status'] != 'present':
            continue
        name = item['program']
        require(is_firmware_name(name), f'相邻固件路径冲突 {name}')
        path = Path(source).parent / name
        require(sources.setdefault(path, item['sha256']) == item['sha256'], f'相邻固件摘要不符 {name}')
    return sources


def copy_firmware(source, stage, firmware):
    """只复制回读报告中存在的相邻固件，缺失项由调用方按操作语义处理。"""
    return copy_files(firmware_sources(source, firmware), stage)


def verify_firmware(source, firmware):
    for path, signature in firmware_sources(source, firmware).items():
        require(not path.is_symlink() and digest(path) == signature, f'固件摘要变化 {path.name}')


def _profile(row):
    from .profiles import is_f401, profile_for
    model, props = row['device'], row['properties']
    profile = {'AT89C51': 'at89c51', 'STM32F103C8': 'stm32f103c8t6', 'BLUEPILL': 'bluepill'}.get(model)
    if is_f401(model):
        profile = model.lower() + ('u6' if model[-2] == 'C' else 't6')
    if not profile:
        raise EvidenceMissing(f"{row['ref']}.PROGRAM 未验证型号 {model}")
    doc = profile_for({'mcu': {'profile': profile, 'device': model}})
    expected = 'DIL40' if model == 'AT89C51' else doc['package']
    require(props.get('PACKAGE', '') == expected, f"{row['ref']}.PROGRAM 封装应为 {expected!r}")
    if model == 'AT89C51':
        require(props.get('ROM') == '4096', f"{row['ref']} ROM 应为 4096 字节")
    return doc


def validate_firmware(project, data, override=None):
    """按每个器件验证 PROGRAM 文件和镜像，更新回读中的绑定并返回待复制文件摘要。"""
    from .arm_image import load_arm_image
    from .ihex import parse_hex
    sources, images = {}, {}
    for item in data['firmware']:
        name, ref = item['program'], item['ref']
        label = f'{ref}.PROGRAM {name!r}'
        require(is_firmware_name(name), f'{label} 须为同目录固件')
        path = Path(project).parent / name
        require(not path.is_symlink(), f'{label} 固件路径为链接')
        if override and ref == override[0]:
            src = override[1]
            require(name == src.name and not src.is_symlink(), f'{label} 新固件文件名或路径不符')
            if not src.is_file():
                raise FileNotFoundError(f'{label} 缺少文件 {src}')
            require(not path.exists() or digest(path) == digest(src), f'{label} 同名异内容')
            if not path.exists():
                path = src
        if not path.is_file():
            raise FileNotFoundError(f'{label} 缺少文件 {path}')
        raw = path.read_bytes()
        signature = sha(raw)
        if item.get('sha256'):
            require(item['sha256'] == signature, f'{label} 固件摘要变化')
        item.update(status='present', sha256=signature)
        require(images.setdefault(name.casefold(), (name, signature)) == (name, signature), f'{label} 同名冲突')
        row = component(data, ref)
        profile = _profile(row)
        try:
            if row['device'] == 'AT89C51':
                require(path.suffix.lower() == '.hex', 'AT89C51 仅支持 Intel HEX')
                parse_hex(raw)
            else:
                load_arm_image(raw, path.suffix, profile)
        except ValueError as exc:
            raise ValueError(f'{label} {exc}') from exc
        sources[path] = signature
    return sources


def sdf_part_values(path):
    """逻辑 SDF 的主值在 PARTLIST 第三列，独立于其后的 KEY=VALUE 属性。"""
    from .net_targets import sdf_fields as _fields, sdf_name as _sdf_name, sdf_unquote as _unquote
    values = {}
    active = False
    for line in Path(path).read_text(encoding='latin1').splitlines():
        line = line.strip()
        if line.startswith('*'):
            active = line.startswith('*PARTLIST,')
        elif active and line:
            fields = _fields(line)
            require(len(fields) >= 3, f'invalid SDF part {fields}')
            values[_sdf_name(_unquote(fields[0]))] = _unquote(fields[2])
    return values
