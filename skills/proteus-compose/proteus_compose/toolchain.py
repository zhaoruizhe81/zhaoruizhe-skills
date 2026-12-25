"""Isolated CubeMX/MDK runs and STM32 firmware handoff without a Proteus session."""

import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import signal
import stat
import subprocess
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET

from .arm_image import load_arm_image
from .profiles import profile_for


REPORT = 'toolchain.report.json'
_MIB = 1024 * 1024
_MAX_TREE = 96 * _MIB
_MAX_FILE = 32 * _MIB
_MAX_LOG = 4 * _MIB
_MIN_FREE = 15 * 1024 * _MIB
_BUILD_DIRS = {'n5-objects', 'n5-listings', '.git', '.svn'}
_BUILD_FILES = {'.hex', '.axf', '.elf', '.o', '.obj', '.d', '.crf', '.dep', '.map', '.lst',
                '.sbr', '.htm', '.lnp', '.log', '.uvoptx', '.uvguix'}
_TOKEN = r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}'
_IDENTITY = re.compile(rb'PROTEUS_VARIANT=([a-zA-Z0-9][a-zA-Z0-9_-]{0,63})\x00')


class ToolError(RuntimeError):
    """Native tool launch, execution or resource failure."""


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _is_link(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & 0x400)


def _read(path, limit=_MAX_FILE):
    if not path.is_file() or _is_link(path):
        raise ValueError(f'需要普通文件 {path}')
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError(f'文件为空或超过 {limit} 字节 {path}')
    return data


def _token(value, field):
    if not isinstance(value, str) or not re.fullmatch(_TOKEN, value):
        raise ValueError(f'{field} 须为 1–64 个 ASCII 字母、数字、连字符或下划线，并以字母或数字开头')
    return value


def _profile(device):
    key = device.lower()
    if key == 'stm32f103c8t6':
        name = 'STM32F103C8'
    elif re.fullmatch(r'stm32f401(?:c[bcde]u6|[rv][bcde]t6)', key):
        name = device[:11].upper()
    else:
        raise ValueError(f'未登记的 STM32 固件目标 {device!r}')
    return profile_for({'mcu': {'device': name, 'profile': key}})


def identify_firmware(raw, device, variant):
    """Check the flash image and read a variant marker from contiguous loaded bytes."""
    _token(variant, 'variant')
    image = load_arm_image(raw, '.hex', _profile(device))
    digest = hashlib.sha256()
    variants = set()
    start = last = None
    block = bytearray()

    def inspect_block():
        if block:
            digest.update(start.to_bytes(4, 'big') + len(block).to_bytes(4, 'big') + block)
            variants.update(match.decode('ascii') for match in _IDENTITY.findall(block))

    for address in sorted(image):
        if last is None or address != last + 1:
            inspect_block()
            block.clear()
            start = address
        block.append(image[address])
        last = address
    inspect_block()
    if variants != {variant}:
        raise ValueError(f'HEX 变体应为 {variant!r}，载入区标记为 {sorted(variants)!r}')
    return {'device': device.upper(), 'variant': variant, 'sha256': _sha(raw),
            'flashSha256': digest.hexdigest(), 'bytes': len(raw), 'loadedBytes': len(image)}


def _document(raw):
    obj = json.loads(raw)
    if not isinstance(obj, dict):
        raise ValueError('报告顶层须为 JSON 对象')
    return obj


def _verified_hex(args, report):
    report['stage'] = 'firmware-identity'
    build_raw = _read(args.identity)
    build = _document(build_raw)
    expected = build.get('firmware')
    if (build.get('schemaVersion') != 1 or build.get('command') != 'mdk' or
            build.get('status') != 'pass' or build.get('exitCode') != 0 or
            not isinstance(expected, dict) or build.get('artifacts') != {'firmware.hex': expected.get('sha256')}):
        raise ValueError('需要成功的 MDK 构建报告及已发布的固件摘要')
    if expected.get('variant') != args.variant or expected.get('device') != args.device.upper():
        raise ValueError('请求的芯片或变体与构建报告不符')
    if args.firmware.suffix.lower() != '.hex':
        raise ValueError('要求 Intel HEX 固件文件')
    raw = _read(args.firmware, _MAX_LOG)
    report['inputs'].update(identitySha256=_sha(build_raw), firmwareSha256=_sha(raw),
                            buildRunId=build.get('runId'))
    if report['inputs']['firmwareSha256'] != expected['sha256']:
        raise ValueError('固件 SHA-256 与构建报告不符')
    identity = identify_firmware(raw, args.device, args.variant)
    if identity != expected:
        raise ValueError('固件装载摘要与构建报告不符')
    report['firmware'] = identity
    return raw


def _prepare(args, out, report):
    firmware = _verified_hex(args, report)
    report['stage'] = 'project-binding'
    if args.project.suffix.lower() != '.pdsprj':
        raise ValueError('要求 .pdsprj 工程')
    if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*\.[hH][eE][xX]', args.firmware.name):
        raise ValueError('Proteus 工程的固件文件名须为 ASCII 裸文件名')
    receipt_raw = _read(args.receipt)
    receipt = _document(receipt_raw)
    project = _read(args.project)
    artifacts, checks, inputs = (receipt.get(key) for key in ('artifacts', 'checks', 'inputs'))
    if not all(isinstance(value, dict) for value in (artifacts, checks, inputs)):
        raise ValueError('工程发布报告缺少 artifacts、checks 或 inputs')
    published = checks.get('publish')
    readback = checks.get('readback')
    if (receipt.get('command') != 'compose' or receipt.get('exitCode') != 0 or
            not isinstance(published, dict) or published.get('status') != 'pass' or
            not isinstance(readback, dict) or readback.get('status') != 'pass'):
        raise ValueError('需要通过回读并已发布的 Proteus Compose 工程报告')
    images = [name for name in artifacts if Path(name).suffix.lower() in ('.hex', '.axf', '.elf')]
    hashes = {args.project.name: _sha(project), args.firmware.name: _sha(firmware)}
    if (images != [args.firmware.name] or inputs.get('firmware') != hashes[args.firmware.name]
            or any(artifacts.get(name) != digest for name, digest in hashes.items())):
        raise ValueError('工程或固件文件名与 SHA-256 未同时匹配 Proteus 发布报告')
    report['inputs'].update(projectSha256=hashes[args.project.name], receiptSha256=_sha(receipt_raw))
    report['stage'] = 'prepare-copy'
    run = out / 'run'
    run.mkdir()
    try:
        for name, raw in ((args.project.name, project), (args.firmware.name, firmware)):
            with (run / name).open('xb') as stream:
                stream.write(raw)
            if _sha(_read(run / name)) != hashes[name]:
                raise ValueError(f'运行副本摘要不符 {name}')
    except BaseException:
        shutil.rmtree(run)
        raise
    report['artifacts'] = {f'run/{name}': digest for name, digest in hashes.items()}
    report['runProject'] = f'run/{args.project.name}'


def _tree(root, *, exclude=None):
    """Enumerate a bounded tree without following filesystem links or junctions."""
    def unreachable(exc):
        raise exc

    size = 0
    files = []
    entries = 0
    for current, dirs, names in os.walk(root, onerror=unreachable):
        path = Path(current)
        if exclude:
            dirs[:] = [name for name in dirs if not exclude(path / name, True)]
            names = [name for name in names if not exclude(path / name, False)]
        for name in sorted(dirs + names):
            item = path / name
            entries += 1
            if entries > 4096 or _is_link(item):
                raise ValueError(f'目录成员数超限或含符号链接/联接点 {item}')
            info = item.stat()
            if stat.S_ISDIR(info.st_mode):
                continue
            if not stat.S_ISREG(info.st_mode):
                raise ValueError(f'目录含特殊文件 {item}')
            size += info.st_size
            if size > _MAX_TREE or info.st_size > _MAX_FILE:
                raise ValueError(f'工作目录或文件超过大小上限 {item}')
            files.append(item)
    return sorted(files)


def _copy_tree(source, target, files):
    hashes = {}
    total = 0
    for path in files:
        name = path.relative_to(source)
        with path.open('rb') as stream:
            data = stream.read(_MAX_FILE + 1)
        total += len(data)
        if len(data) > _MAX_FILE or total > _MAX_TREE:
            raise ValueError(f'复制期间文件大小超过上限 {path}')
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as stream:
            stream.write(data)
        hashes[name.as_posix()] = _sha(data)
    return hashes


def _tool(path, names):
    if path.name.lower() not in names:
        raise ValueError(f'工具文件名应为 {sorted(names)}')
    if not path.is_file():
        raise ToolError(f'工具文件不存在 {path}')
    return str(path.resolve())


def _stop(proc):
    if os.name == 'nt':
        taskkill = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'taskkill.exe'
        try:
            subprocess.run([str(taskkill), '/PID', str(proc.pid), '/T', '/F'],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5,
                           creationflags=subprocess.CREATE_NO_WINDOW, check=False)
        finally:
            if proc.poll() is None:
                proc.kill()
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=5)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            pass
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait(timeout=5)


def _run(argv, cwd, work, out, phase, timeout, report, native_log=None):
    report['stage'] = phase
    console = out / f'{phase}.console.log'
    detail = report['process'] = {'argv': argv, 'cwd': str(cwd), 'timeoutSeconds': timeout,
                                  'console': console.name, 'returnCode': None}
    started = time.monotonic()

    def check_resources():
        if console.stat().st_size > _MAX_LOG or (native_log and native_log.exists()
                                                and native_log.stat().st_size > _MAX_LOG):
            raise ToolError('工具日志超过 4 MiB')
        _tree(work)
        if any(shutil.disk_usage(folder).free < _MIN_FREE for folder in (work, out)):
            raise ToolError('磁盘可用空间低于 15 GiB')

    try:
        with console.open('xb') as stream:
            platform = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {'start_new_session': True}
            proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=stream,
                                    stderr=subprocess.STDOUT, **platform)
            try:
                while True:
                    check_resources()
                    left = timeout - (time.monotonic() - started)
                    if left <= 0:
                        detail['timedOut'] = True
                        raise ToolError(f'{phase} 超时（{timeout:g} 秒）')
                    try:
                        code = proc.wait(timeout=min(2, left))
                    except subprocess.TimeoutExpired:
                        continue
                    check_resources()
                    return code
            except BaseException:
                if proc.poll() is None:
                    _stop(proc)
                raise
            finally:
                detail['returnCode'] = proc.returncode
    finally:
        detail['elapsedSeconds'] = round(time.monotonic() - started, 3)
        if console.exists() and console.stat().st_size > _MAX_LOG:
            with console.open('r+b') as stream:
                stream.truncate(_MAX_LOG)
            detail['consoleTruncated'] = True
        if native_log and native_log.is_file() and not _is_link(native_log):
            with native_log.open('rb') as stream:
                raw = stream.read(_MAX_LOG + 1)
            name = 'mdk.build.log'
            (out / name).write_bytes(raw[:_MAX_LOG])
            detail.update(nativeLog=name, nativeLogSha256=_sha(raw[:_MAX_LOG]),
                          nativeLogTruncated=len(raw) > _MAX_LOG)


def _project_path(folder, value, root):
    windows = PureWindowsPath(value)
    if windows.anchor or any(re.search(r'[:<>"|?*$%\x00-\x1f]', part) for part in windows.parts):
        raise ValueError(f'MDK 工程引用须为普通相对路径 {value!r}')
    path = folder.joinpath(*windows.parts).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f'MDK 工程引用超出源码目录 {value!r}')
    return path


def _project_settings(project, root, target, device):
    raw = _read(project, _MAX_LOG)
    if b'\x00' in raw or re.search(rb'<!\s*(?:DOCTYPE|ENTITY)\b', raw, re.I):
        raise ValueError('MDK 工程须为无 DTD 的普通 UTF-8 XML')
    tree = ET.ElementTree(ET.fromstring(raw))
    targets = tree.getroot().find('Targets')
    if targets is None:
        raise ValueError('MDK 工程缺少 Targets')
    matches = [item for item in targets.findall('Target') if item.findtext('TargetName') == target]
    if len(matches) != 1 or target.startswith(('-', '/')) or any(c in target for c in '\r\n"'):
        raise ValueError(f'MDK 工程没有唯一、可选的目标 {target!r}')
    selected, = matches
    for item in list(targets):
        if item is not selected:
            targets.remove(item)
    if selected.findtext('ToolsetName') != 'ARM-ADS':
        raise ValueError('MDK 工程目标须使用 ARM 工具链')
    common = selected.find('TargetOption/TargetCommonOption')
    if common is None:
        raise ValueError('MDK 目标缺少 TargetCommonOption')
    actual = common.findtext('Device', '').upper()
    expected = device.upper()
    if actual != expected and actual != expected[:-1] + 'X':
        raise ValueError(f'MDK 目标芯片 {actual!r} 与请求 {expected!r} 不符')
    if common.findtext('CreateExecutable') != '1' or common.findtext('CreateHexFile') != '1':
        raise ValueError('MDK 目标须启用 CreateExecutable 与 CreateHexFile')
    output = _token(common.findtext('OutputName'), 'MDK OutputName')
    for element in tree.getroot().iter():
        value = (element.text or '').strip()
        tag = element.tag
        if (tag in {'UserProg1Name', 'UserProg2Name', 'CustomArgument', 'CommandString'} and value or
                tag == 'FileType' and value == '7'):
            raise ValueError(f'MDK 工程包含外部构建命令 {tag}')
        if tag in {'RunUserProg1', 'RunUserProg2', 'CreateBatchFile'}:
            element.text = '0'
        if value and tag in {'Misc', 'MiscControls'}:
            if re.search(r'[@/\\]|(?:^|\s)(?:-o\b|--(?:via|output|list|depend)\b)', value, re.I):
                raise ValueError(f'MDK {tag} 包含外部参数文件、路径或输出重定向')
        if value and tag in {'FilePath', 'ScatterFile', 'IncludePath', 'IncludeLibsPath', 'IncludeLibs',
                             'LinkerInputFile', 'OutputDirectory', 'ListingPath'}:
            for item in (value.split(';') if tag.startswith('Include') else [value]):
                if not item.strip():
                    continue
                path = _project_path(project.parent, item.strip(), root)
                if tag == 'FilePath' or tag == 'ScatterFile' and path.is_file():
                    _read(path)
    for key, value in [('OutputDirectory', '.\\n5-objects\\'), ('ListingPath', '.\\n5-listings\\')]:
        element = common.find(key)
        if element is None:
            element = ET.SubElement(common, key)
        element.text = value
    return tree, output


def _mdk(args, work, out, report):
    report['stage'] = 'mdk-input'
    _profile(args.device)
    _token(args.variant, 'variant')
    root = args.source_root.resolve()
    project = args.project.absolute()
    if (project.suffix.lower() != '.uvprojx' or not root.is_dir() or _is_link(args.source_root)
            or not project.resolve().is_relative_to(root) or _is_link(project)):
        raise ValueError('需要源码目录内的 .uvprojx 工程')
    project = project.resolve()
    tool = _tool(args.uv4, {'uv4.exe'})

    def exclude(path, directory):
        if directory:
            return path.name.lower() in _BUILD_DIRS or path.resolve() in (out, work)
        return path.suffix.lower() in _BUILD_FILES

    staged = work / 'source'
    inputs = _copy_tree(root, staged, _tree(root, exclude=exclude))
    path = staged / project.relative_to(root)
    if not path.is_file():
        raise ValueError('MDK 工程没有进入源码副本')
    # Revalidate and transform the exact snapshot that will be built.
    tree, name = _project_settings(path, staged, args.target, args.device)
    tree.write(path, encoding='utf-8', xml_declaration=True)
    report['inputs'].update(sourceFiles=inputs, project=project.relative_to(root).as_posix(),
                            target=args.target, stagedProjectSha256=_sha(_read(path)))
    objects = path.parent / 'n5-objects'
    objects.mkdir()
    (path.parent / 'n5-listings').mkdir()
    log = work / 'build.log'
    argv = [tool, '-r', str(path), '-t', args.target, '-o', str(log)]
    code = _run(argv, path.parent, work, out, 'mdk-build', args.timeout, report, log)
    if code not in (0, 1):
        raise ToolError(f'MDK 构建退出码 {code}，见日志')
    text = _read(log, _MAX_LOG).decode('utf-8', errors='replace')
    summary = re.findall(r'(\d+)\s+Error\(s\),\s*(\d+)\s+Warning\(s\)', text, re.I)
    if not summary or any(int(errors) for errors, _ in summary):
        raise ToolError('MDK 日志未确认零错误构建')
    report['buildSummary'] = {'errors': 0, 'warnings': int(summary[-1][1])}
    report['stage'] = 'mdk-output'
    raw = _read(objects / f'{name}.hex', _MAX_LOG)
    report['stage'] = 'firmware-identity'
    identity = identify_firmware(raw, args.device, args.variant)
    with (out / 'firmware.hex').open('xb') as stream:
        stream.write(raw)
    report.update(firmware=identity, artifacts={'firmware.hex': identity['sha256']})


def _relocate_cube_project(project, root):
    """Normalize CubeMX paths rooted in this exact generation directory."""
    doc = ET.ElementTree(ET.fromstring(_read(project, _MAX_LOG)))
    prefix = root.as_posix().rstrip('/')
    rewritten = 0
    duplicates = 0

    def portable(path):
        nonlocal rewritten
        normalized = path.replace('\\', '/')
        for absolute in (prefix + '/', '../' + prefix + '/'):
            if not normalized.casefold().startswith(absolute.casefold()):
                continue
            relative = '../' + normalized[len(absolute):]
            if not _project_path(project.parent, relative, root).exists():
                raise ValueError(f'CubeMX 工程引用缺失 {relative}')
            rewritten += 1
            return relative
        return path

    for element in doc.iter():
        if element.tag in {'FilePath', 'IncludePath', 'ScatterFile'} and element.text:
            element.text = ';'.join(portable(path) for path in element.text.split(';'))
    for groups in doc.findall('Targets/Target/Groups'):
        user = groups.find("Group[GroupName='Application/User']/Files")
        if user is None:
            continue
        for group in groups.findall('Group'):
            name = group.findtext('GroupName', '').replace('\\', '/')
            files = group.find('Files')
            if (name.casefold() == ('Application/User/' + prefix).casefold() and files is not None and
                    ET.canonicalize(ET.tostring(files), strip_text=True) ==
                    ET.canonicalize(ET.tostring(user), strip_text=True)):
                groups.remove(group)
                duplicates += 1
    if rewritten or duplicates:
        doc.write(project, encoding='utf-8', xml_declaration=True)
    return rewritten, duplicates


def _cubemx(args, work, out, report):
    report['stage'] = 'cubemx-input'
    name = _token(args.name, '项目名')
    tool = _tool(args.cubemx, {'stm32cubemx.exe', 'stm32cubemx'})
    argv = [tool]
    if os.name == 'nt':
        # The Windows launcher returns before javaw exits. Own the bundled JVM instead.
        java = Path(tool).parent / 'jre' / 'bin' / 'java.exe'
        argv = [_tool(java, {'java.exe'}), '-Dfile.encoding=UTF-8', '-Dsun.java2d.d3d=false',
                '-Djavax.net.ssl.trustStoreType=WINDOWS-ROOT',
                '--add-exports=java.desktop/sun.awt=ALL-UNNAMED',
                '--add-opens=java.desktop/java.awt=ALL-UNNAMED', '-jar', tool]
    target = work / name
    if args.ioc:
        if args.ioc.suffix.lower() != '.ioc':
            raise ValueError('要求 .ioc 配置文件')
        raw = _read(args.ioc, 256 * 1024)
        for line in raw.decode('utf-8-sig').splitlines():
            key, _, value = line.partition('=')
            normalized = key.strip().lower()
            if value.strip() and ('script' in normalized or 'useraction' in normalized):
                raise ValueError(f'CubeMX 配置包含用户脚本设置 {key}')
            if value.strip() and normalized.startswith('projectmanager.') and any(
                    word in normalized for word in ('location', 'path', 'filename', 'projectname')):
                _project_path(work, value.strip(), work)
        (work / 'input.ioc').write_bytes(raw)
        report['inputs']['iocSha256'] = _sha(raw)
        load = f'config load {work / "input.ioc"}'
    else:
        load = f'load {_token(args.mcu, "MCU")}'
        report['inputs']['mcu'] = args.mcu
    commands = [load, f'project name {name}', f'project path {target}',
                'project toolchain MDK-ARM V5']
    if args.firmware_package:
        package = args.firmware_package.resolve()
        if not package.is_dir() or not re.fullmatch(r'[A-Za-z0-9_./:-]+', package.as_posix()):
            raise ValueError('CubeMX 固件包须为已存在且路径不含空格或非 ASCII 字符的目录')
        commands.append(f'project setCustomFWPath {package}')
        report['inputs']['firmwarePackage'] = str(package)
    script = work / 'generate.txt'
    script.write_text('\n'.join([*commands, 'project generate noFirmwareDownload', 'exit', '']), encoding='ascii')
    report['inputs']['scriptSha256'] = _sha(_read(script))
    (out / script.name).write_bytes(_read(script))
    code = _run([*argv, '-q', str(script)], work, work, out, 'cubemx-generate', args.timeout, report)
    if code:
        raise ToolError(f'CubeMX 退出码 {code}，见日志')
    report['stage'] = 'cubemx-output'
    if not target.is_dir() or _is_link(target):
        raise ValueError('CubeMX 未生成项目目录')
    files = _tree(target)
    project = target / 'MDK-ARM' / f'{name}.uvprojx'
    ioc = target / f'{name}.ioc'
    if ioc not in files or project not in files or not any(p.name == 'main.c' for p in files):
        raise ValueError('CubeMX 未同时生成 .ioc、MDK-ARM 工程和 main.c')
    config = dict(line.split('=', 1) for line in _read(ioc, 256 * 1024).decode('utf-8-sig').splitlines()
                  if '=' in line and not line.startswith('#'))
    if args.mcu and config.get('Mcu.CPN', '').upper() != args.mcu.upper():
        raise ValueError('CubeMX 生成的配置与请求 MCU 料号不符')
    component = config.get('Mcu.CPN', '')
    generated_target = ET.fromstring(_read(project, _MAX_LOG)).findtext('Targets/Target/TargetName')
    if not generated_target or not component:
        raise ValueError('CubeMX 生成的 MDK 工程没有目标')
    rewrites, duplicates = _relocate_cube_project(project, target)
    _project_settings(project, target, generated_target, component)
    report['generatedPaths'] = {'rewritten': rewrites, 'duplicateGroupsRemoved': duplicates}
    generated = out / 'generated'
    try:
        hashes = _copy_tree(target, generated, files)
    except BaseException:
        if generated.exists():
            shutil.rmtree(generated)
        raise
    report['artifacts'] = {f'generated/{path}': digest for path, digest in hashes.items()}
    report['generatedProject'] = f'generated/{project.relative_to(target).as_posix()}'


def execute(args):
    """Run one subcommand. An existing output directory is always a caller error."""
    if args.command == 'mdk' and args.out.resolve().is_relative_to(args.source_root.resolve()):
        raise ValueError('输出目录须位于源码目录之外')
    args.out.mkdir(parents=True, exist_ok=False)
    out = args.out.resolve()
    report = {'schemaVersion': 1, 'runId': uuid.uuid4().hex, 'command': args.command,
              'stage': 'input', 'inputs': {}, 'artifacts': {}}
    try:
        if args.command in ('cubemx', 'mdk'):
            if not 0 < args.timeout <= 300:
                raise ValueError('超时须大于 0 且不超过 300 秒')
            scratch = (args.scratch or Path(tempfile.gettempdir())).resolve()
            if not scratch.is_dir() or not re.fullmatch(r'[A-Za-z0-9_./:\\-]+', str(scratch)):
                raise ValueError('请用 --scratch 指定已存在且不含空格或非 ASCII 字符的工具暂存目录')
            if args.command == 'mdk' and scratch.is_relative_to(args.source_root.resolve()):
                raise ValueError('工具暂存目录须位于源码目录之外')
            if any(shutil.disk_usage(folder).free < 20 * 1024 * _MIB for folder in (scratch, out)):
                raise ToolError('工具暂存盘和输出盘须各有至少 20 GiB 可用空间')
            with tempfile.TemporaryDirectory(prefix='prq-n5-', dir=scratch) as temp:
                action = _cubemx if args.command == 'cubemx' else _mdk
                action(args, Path(temp), out, report)
        elif args.command == 'verify':
            _verified_hex(args, report)
        else:
            _prepare(args, out, report)
    except (ValueError, ET.ParseError) as exc:
        report.update(status='fail', exitCode=1, reason=str(exc))
    except (OSError, subprocess.SubprocessError, ToolError) as exc:
        report.update(status='error', exitCode=2, reason=str(exc))
    except KeyboardInterrupt:
        report.update(status='error', exitCode=130, reason='已中断')
    else:
        report.update(status='pass', exitCode=0, stage='complete')
    with (out / REPORT).open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write('\n')
    return report
