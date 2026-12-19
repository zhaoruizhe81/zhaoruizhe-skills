"""Read every output stream to EOF (CRC), checking raw names and source digests."""
import argparse
from pathlib import Path

from zip_core import digest_stream
from zip_reader import open_archive


def verify_archive(path, expected=None, max_entries=100000, max_size=8 * 1024**3):
    seen = set()
    with open_archive(path, max_entries=max_entries) as (zf, entries):
        if sum(i.file_size for i, _ in entries) > max_size:
            raise ValueError('校验超出字节上限')
        for info, raw in entries:
            name = raw.decode('utf-8')
            if name != info.filename or (not name.isascii() and not info.flag_bits & 0x800):
                raise ValueError(f'UTF-8 或 EFS 不匹配 {name!r}')
            if name in seen:
                raise ValueError(f'ZIP 条目重名 {name!r}')
            seen.add(name)
            with zf.open(info) as stream:
                digest = digest_stream(stream, info.file_size)
            if expected is not None and expected.get(name) != (info.file_size, digest):
                raise ValueError(f'条目或内容与源不匹配 {name!r}')
        if expected is not None and seen != expected.keys():
            raise ValueError('产物缺少预期条目')


def verify(path):
    try:
        verify_archive(Path(path))
    except Exception:
        return False
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path)
    try:
        verify_archive(parser.parse_args().zip)
    except Exception as exc:
        parser.exit(1, f'校验失败 {exc}\n')
    print('UTF-8、EFS、文件大小及 CRC 校验通过')
