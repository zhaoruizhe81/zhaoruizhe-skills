"""Shared planning, resource accounting and streaming for the three commands."""
import hashlib
import os
import shutil
import stat
import time
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from name_codec import decode_name
from path_safety import PathPlan
from zip_reader import open_archive

CHUNK = 512 * 1024
WRITE_RATE = 20_000_000


@dataclass
class Member:
    name: str
    directory: bool
    size: int
    source: Path | zipfile.ZipInfo
    row: dict


class Job:
    def __init__(self, args):
        self.args = args
        self.rows = []
        self.warnings = []
        self.total = 0
        self.tick = time.monotonic()

    def account(self, size):
        if len(self.rows) >= self.args.max_entries:
            raise ValueError('超过累计条目上限')
        self.total += size
        if self.total > self.args.max_total_size:
            raise ValueError('超过累计解压字节上限')

    def throttle(self, count):
        # A single allowance covers all files, including nested archives.
        now = time.monotonic()
        self.tick = max(self.tick, now - CHUNK / WRITE_RATE) + count / WRITE_RATE
        if self.tick - now >= 0.01:
            time.sleep(self.tick - now)


def check_space(parent, size):
    if shutil.disk_usage(parent).free < size:
        raise OSError(f'磁盘空间不足，需要至少 {size} 字节')


def digest_stream(src, expected, dst=None, job=None):
    digest = hashlib.sha256()
    count = 0
    while block := src.read(CHUNK):
        count += len(block)
        if count > expected:
            raise ValueError('文件实际大小超出声明')
        if dst is not None:
            job.throttle(len(block))
            if dst.write(block) != len(block):
                raise OSError('未写入完整数据块')
        digest.update(block)
    if count != expected:
        raise ValueError(f'文件大小不匹配，预期 {expected}，实际 {count}')
    return digest.hexdigest()


def _walk(root):
    # Path.rglob can silently skip unreadable directories. Surface these errors.
    with os.scandir(root) as scan:
        children = sorted(scan, key=lambda item: item.name)
    for child in children:
        path = Path(child.path)
        meta = child.stat(follow_symlinks=False)
        if stat.S_ISLNK(meta.st_mode) or getattr(path, 'is_junction', lambda: False)():
            raise ValueError(f'源目录含链接，已中止打包 {path}')
        if stat.S_ISDIR(meta.st_mode):
            yield path, True, 0
            yield from _walk(path)
        elif stat.S_ISREG(meta.st_mode):
            yield path, False, meta.st_size
        else:
            raise ValueError(f'不支持的文件类型 {path}')


def _plan(job, plan, source, name, directory, size, row, scope):
    job.account(size)
    clean = plan.claim(name, is_dir=directory)
    row.update(scope=scope, name=name, path=clean, directory=directory, size=size)
    if clean != name.rstrip('/'):
        job.warnings.append(f'{scope} 路径调整 {name!r} → {clean!r}')
    if len(clean.encode('utf-16-le')) >= 520:
        job.warnings.append(f'Windows 长路径，请检查解压位置 {clean!r}')
    leaf = name.replace('\\', '/').rsplit('/', 1)[-1]
    if (job.args.command == 'repack' and not job.args.keep_metadata and not directory
            and (leaf in {'.DS_Store', 'Thumbs.db'} or leaf.startswith('._'))):
        row['skipped'] = '系统元数据'
        job.warnings.append(f'{scope} 跳过系统元数据 {name!r}')
    job.rows.append(row)
    return Member(clean, directory, size, source, row)


@contextmanager
def inventory(job, src, scope=''):
    plan = PathPlan(on_conflict=job.args.on_conflict)
    members = []
    if src.is_dir():
        if job.args.command != 'repack':
            raise ValueError('需要 ZIP 文件')
        for path, directory, size in _walk(src):
            name = path.relative_to(src).as_posix()
            members.append(_plan(job, plan, path, name, directory, size, {}, scope))
        yield None, members, plan
        return

    with open_archive(src, max_entries=job.args.max_entries - len(job.rows)) as (zf, entries):
        for info, raw in entries:
            result = decode_name(info.flag_bits, raw, info.extra, job.args.encoding)
            row = dict(raw_hex=raw.hex(), efs=bool(info.flag_bits & 0x800),
                       method=result.method, confidence=result.confidence,
                       candidates=result.candidates, warning=result.warning)
            if result.warning:
                job.warnings.append(f'{scope} {result.name!r} {result.warning}')
            if '?' in result.name or '\ufffd' in result.name:
                job.warnings.append(f'{scope} {result.name!r} 包含问号或替换字符，部分原始字节可能已丢失')
            directory = result.name.endswith(('/', '\\'))
            if directory and (info.file_size or info.CRC):
                raise ValueError(f'目录条目含文件数据 {result.name!r}')
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError(f'不处理 ZIP 中的符号链接 {result.name!r}')
            members.append(_plan(job, plan, info, result.name, directory,
                                 info.file_size, row, scope))
        yield zf, members, plan


@contextmanager
def open_member(zf, member):
    if zf is not None:
        with zf.open(member.source) as stream:
            yield stream
        return
    path = member.source
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(f'源文件类型发生变化 {path}')
    with open(
        path, 'rb', opener=lambda p, flags: os.open(p, flags | getattr(os, 'O_NOFOLLOW', 0))
    ) as stream:
        if not os.path.samestat(before, os.fstat(stream.fileno())):
            raise ValueError(f'源文件被替换 {path}')
        yield stream
        if before.st_mtime_ns != os.fstat(stream.fileno()).st_mtime_ns:
            raise ValueError(f'读取期间文件被修改 {path}')


def nested(job, member, depth):
    return (job.args.recursive and depth < job.args.max_depth
            and member.name.lower().endswith('.zip'))
