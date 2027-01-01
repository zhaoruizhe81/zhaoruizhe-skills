from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from .diagnostics import new_report as new_report
from .evidence_io import ROOT as ROOT, EvidenceMissing, digest, dump
from .evidence_io import evidence_file as evidence_file  # noqa: PLC0414 - legacy script imports
from .ihex import parse_hex
from .project_transaction import process_lock
from .runtime import ensure_bundled_core
from .snapshots import resolved as resolved


def check(report, name, action):
    item = report['checks'][name] = {'status': 'untested'}
    try:
        result = action()
    except Exception as exc:
        report['stage'] = name
        item['reason'] = str(exc) or type(exc).__name__
        if isinstance(exc, (ValueError, AssertionError)):
            item['status'] = 'fail'
        raise
    item.update(status='pass', reason='检查通过')
    return result


def firmware(source, manifest):
    path = source.parent / manifest['mcu']['firmware']
    try:
        path.name.encode('latin1')
    except UnicodeEncodeError:
        raise ValueError('/mcu/firmware 文件名无法无损写入 DSN，请使用 ASCII 文件名') from None
    if not path.is_file() or not path.stat().st_size:
        raise ValueError(f'/mcu/firmware 文件缺失或为空 {path}')
    try:
        from .stm32 import is_arm
        if is_arm(manifest):
            from .arm_image import load_arm_image
            from .profiles import profile_for
            load_arm_image(path.read_bytes(), path.suffix.lower(), profile_for(manifest))
        else:
            parse_hex(path.read_bytes())
    except ValueError as exc:
        raise ValueError(f'/mcu/firmware {exc}') from exc
    return path


def environment(report, need_template, *, with_firmware=True):
    ensure_bundled_core()
    from core import lib_scanner
    from core.dsn_builder import DEFAULT_TEMPLATE_PDSPRJ

    lib = Path(lib_scanner.DEFAULT_LIB_DIR).resolve()
    home = lib.parent.parent
    template = Path(DEFAULT_TEMPLATE_PDSPRJ).resolve() if DEFAULT_TEMPLATE_PDSPRJ else home / 'DATA/TEMPLATES/DEFAULT.DTF'
    if with_firmware == 'arm':
        keil = Path(os.environ.get('KEIL_ARM_BIN', 'E:/Tools/Keil_v5/ARM/ARMCC/bin'))
        tools = ('ARMCC.EXE', 'ARMLINK.EXE', 'FROMELF.EXE')
    else:
        keil = Path(os.environ.get('KEIL_C51_BIN', 'E:/Tools/Keil_v5/C51/BIN'))
        tools = ('C51.EXE', 'BL51.EXE', 'OH51.EXE')
    report['environment'] = dict(core=str(Path(lib_scanner.__file__).parent), python=sys.version.split()[0],
                                 home=str(home), library=str(lib), template=str(template),
                                 libraryFound=(lib / 'SYSTEM.LIB').is_file(), templateFound=template.is_file(),
                                 guiFound=(home / 'BIN/PDS.EXE').is_file(),
                                 keil={x: shutil.which(x) or (str(keil / x) if (keil / x).is_file() else None)
                                       for x in tools} if with_firmware else {})
    if os.environ.get('PROTEUS_HOME') and Path(os.environ['PROTEUS_HOME']).resolve() != home:
        raise OSError('PROTEUS_HOME 与实际库路径不符，请在启动前设置环境变量')
    if not report['environment']['libraryFound']:
        raise OSError(f'缺少器件库 {lib}，请在启动前设置 PROTEUS_HOME')
    if need_template and not template.is_file():
        raise OSError(f'缺少模板 {template}')


def readback(project, sch):
    from .readback import check_project, IncompleteReadback
    try:
        return check_project(project, sch)
    except IncompleteReadback as exc:
        raise EvidenceMissing(str(exc)) from exc


def generate(stage, output, fw, sch, model, report, electrical=None):
    ensure_bundled_core()
    from core.dsn_builder import DsnBuilder
    project = stage / output.name
    check(report, 'route', sch.layout_and_route)

    def write():
        if fw is not None:
            shutil.copyfile(fw, stage / fw.name)
        dump(project.with_suffix('.resolved.json'), model)
        if electrical is not None:
            from .snapshots import write_pair
            write_pair(project, electrical, sch)
        sch.render_preview(project.with_suffix('.preview.png'))
        DsnBuilder().build_pdsprj(sch, project)

    def inspect():
        if fw is not None and digest(stage / fw.name) != report['inputs']['firmware']:
            raise ValueError('固件摘要不一致')
        return readback(project, sch)

    check(report, 'generate', write)
    report['readback'] = check(report, 'readback', inspect)
    report['artifacts'] = {p.name: digest(p) for p in sorted(stage.iterdir())}


def publish(stage, output, report, replace, sch):
    """Serialize publishers in a directory, including projects sharing a HEX name."""
    parent = output.parent
    with process_lock(parent):
        if os.path.lexists(parent / '.prq-publish.lock'):
            raise ValueError(f'发布目录忙 {parent}')
        target = output
        receipt = output.with_suffix('.report.json')
        files = [*report['artifacts'], receipt.name]
        if (output.name not in report['artifacts'] or len({n.casefold() for n in files}) != len(files)
                or any(Path(n).name != n or n in ('', '.', '..') for n in files)):
            raise ValueError('发布文件名异常或冲突')
        old = [name for name in files if os.path.lexists(parent / name)]
        if old:
            if not replace or not receipt.is_file() or receipt.is_symlink():
                raise ValueError(f'目标已存在，请另选输出目录 {old}')
            prior_receipt = digest(receipt)
            prior = json.loads(receipt.read_text(encoding='utf-8'))['artifacts']
            if any(n.lower().endswith(('.hex', '.axf', '.elf')) and n not in files for n in prior):
                raise ValueError('本次固件文件集合已变化，请另选发布目录以保留旧固件')
            if output.with_suffix('.scene.json').name in prior and output.with_suffix('.scene.json').name not in files:
                raise ValueError('上次构建附带快照，请加 --snapshots 同步更新或另选目录')
            changed = [n for n in old if n != receipt.name and
                       ((parent / n).is_symlink() or not (parent / n).is_file() or
                        prior.get(n) != digest(parent / n))]
            if changed:
                if output.name in changed and output.is_file() and not output.is_symlink():
                    try:
                        report['previousReadback'] = readback(output, sch)
                    except Exception as exc:
                        report['previousDifference'] = str(exc)
                parent = parent / ('revision-' + report['runId'])
                parent.mkdir()
                target = parent / output.name
                report['preserved'] = changed
                old = []
        backup = stage.parent / 'previous'
        backup.mkdir()
        moved = {}
        try:
            for n in old:
                (parent / n).rename(backup / n)
                saved = backup / n
                if saved.is_symlink() or digest(saved) != (prior_receipt if n == receipt.name else prior[n]):
                    raise ValueError(f'原文件已变动 {n}')
            report['published'] = [str(parent / n) for n in files]
            report['checks']['publish'] = dict(status='pass', reason='整组检查通过，报告最后发布')
            from .diagnostics import finish
            finish(report, 0)
            dump(stage / receipt.name, report)
            for n in files:
                src, dst = stage / n, parent / n
                expected = digest(src) if n == receipt.name else report['artifacts'][n]
                if src.is_symlink() or digest(src) != expected or os.path.lexists(dst):
                    raise ValueError(f'发布文件变动或目标被占用 {n}')
                moved[n] = src.stat(), expected
                src.rename(dst)
        except BaseException:
            report['published'] = []
            report['checks']['publish'] = dict(status='fail', reason='发布中断')
            for n in reversed(moved):
                dst = parent / n
                identity, expected = moved[n]
                if (not os.path.lexists(stage / n) and os.path.lexists(dst)
                        and os.path.samestat(dst.lstat(), identity) and digest(dst) == expected):
                    dst.rename(stage / n)
            for p in backup.iterdir():
                if not os.path.lexists(parent / p.name):
                    p.rename(parent / p.name)
            if any(backup.iterdir()):
                report['backupPath'] = str(backup)
            raise
        return target
