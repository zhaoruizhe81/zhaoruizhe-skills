"""在同一文件系统暂存工程，复核成功再发布，失败时只回收自己创建的文件。"""

import os
import stat
from contextlib import ExitStack, contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory, gettempdir
from unicodedata import normalize

from .validation import require


@contextmanager
def process_lock(path):
    """按实际输出目录占锁。锁文件仅供内核加锁，进程退出即释放，无需凭 PID 删锁。"""
    target = Path(path).resolve()
    key = sha256(os.fsencode(normalize('NFC', str(target)).casefold())).hexdigest()
    folder = Path(gettempdir()) / ('prq-locks-' + (str(os.getuid()) if os.name != 'nt' else 'user'))
    folder.mkdir(mode=0o700, exist_ok=True)
    info = folder.lstat()
    require(stat.S_ISDIR(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            and (os.name == 'nt' or info.st_uid == os.getuid() and not info.st_mode & 0o022), f'锁目录异常 {folder}')
    lock = folder / key
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        identity = os.fstat(fd)
        require(stat.S_ISREG(identity.st_mode) and identity.st_nlink == 1, f'锁文件异常 {lock}')
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            # 另一进程可能在 open 和加锁之间已释放并删除了旧文件。
            if not os.path.samestat(lock.lstat(), identity):
                raise BlockingIOError
        except (BlockingIOError, PermissionError, FileNotFoundError) as exc:
            raise ValueError(f'目录忙 {target}') from exc
        try:
            yield
        finally:
            if os.name != 'nt' and not os.fstat(fd).st_size:
                _remove_owned(lock, identity)
    finally:
        os.close(fd)


def _remove_owned(path, identity):
    try:
        current = path.lstat()
        if (os.path.samestat(current, identity) and current.st_size == identity.st_size
                and current.st_mtime_ns == identity.st_mtime_ns):
            path.unlink()
    except FileNotFoundError:
        pass


@contextmanager
def new_files():
    """返回独占创建二进制文件的函数。同一批文件全部写完、校验成功后才保留。"""
    with ExitStack() as locks, ExitStack() as undo:
        held = set()

        @contextmanager
        def create(path):
            folder = path.parent.resolve()
            if folder not in held:
                locks.enter_context(process_lock(folder))
                held.add(folder)
            stream = path.open('xb')
            identity = os.fstat(stream.fileno())
            try:
                with stream:
                    yield stream
            finally:
                # Windows 写入时间可能到关闭时才更新。撤销前同时核对文件身份和关闭后的状态。
                if os.path.lexists(path):
                    saved = path.lstat()
                    if os.path.samestat(saved, identity):
                        undo.callback(_remove_owned, path, saved)

        yield create
        undo.pop_all()


def _publish_files(stage, out, names):
    # edit 在既有回执目录中依次发布固件和工程。最后一个链接失败时也要撤回前面的链接。
    with ExitStack() as undo:
        require(out.is_dir() and not out.is_symlink(), f'发布目录异常 {out}')
        for name in names:
            require(Path(name).name == name and name not in ('', '.', '..'), f'发布文件名异常 {name!r}')
            source, dest = stage / name, out / name
            require(not source.is_symlink() and source.is_file(), f'暂存文件异常 {source}')
            identity = source.stat()
            os.link(source, dest)
            undo.callback(_remove_owned, dest, identity)
        undo.pop_all()


@contextmanager
def staged_project(out, *, publish=None):
    """默认整目录更名。指定 publish 时按给定文件名顺序发布到已创建的报告目录。"""
    out = Path(out)
    if publish is None:
        require(not os.path.lexists(out), f'输出目录已存在 {out}')
        out.parent.mkdir(parents=True, exist_ok=True)
    else:
        require(out.is_dir() and not out.is_symlink(), f'发布目录异常 {out}')
    with process_lock(out), TemporaryDirectory(dir=out.parent if publish is None else out) as tmp:
        stage = Path(tmp) / 'stage'
        stage.mkdir()
        yield stage
        if publish is None:
            require(not os.path.lexists(out), f'输出目录已存在 {out}')
            stage.rename(out)
        else:
            _publish_files(stage, out, publish)
