"""在同一文件系统暂存工程，复核成功再发布，失败时只回收自己创建的文件。"""

import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from .validation import require


def _remove_owned(path, identity):
    try:
        if os.path.samestat(path.lstat(), identity):
            path.unlink()
    except FileNotFoundError:
        pass


@contextmanager
def new_files():
    """返回独占创建二进制文件的函数。同一批文件全部写完、校验成功后才保留。"""
    with ExitStack() as undo:
        @contextmanager
        def create(path):
            with path.open('xb') as stream:
                undo.callback(_remove_owned, path, os.fstat(stream.fileno()))
                yield stream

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
    with TemporaryDirectory(dir=out.parent if publish is None else out) as tmp:
        stage = Path(tmp) / 'stage'
        stage.mkdir()
        yield stage
        if publish is None:
            require(not os.path.lexists(out), f'输出目录已存在 {out}')
            stage.rename(out)
        else:
            _publish_files(stage, out, publish)
