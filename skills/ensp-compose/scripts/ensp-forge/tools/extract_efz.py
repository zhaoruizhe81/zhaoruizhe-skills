"""只读扫描 flash.efz 中的普通单卷 ZIP，保留每份 vrpcfg.cfg 候选。"""

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import struct
import sys
import zipfile
import zlib

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ensp_forge.compiler.efz import startup_archive


EOCD = struct.Struct('<4s4H2IH')
MAX_CFG = 8 * 1024 * 1024
ZIP_ERRORS = (zipfile.BadZipFile, RuntimeError, EOFError, ValueError, zlib.error, struct.error)


def archives(data):
    # 从中央目录反推 ZIP 起点，避免把前一份归档或夹在中间的垃圾算进去。
    for match in re.finditer(rb'PK\x05\x06', data):
        pos = match.start()
        if pos + EOCD.size > len(data):
            break
        _, disk, first, count, total, size, offset, comment = EOCD.unpack_from(data, pos)
        start = pos - size - offset
        end = pos + EOCD.size + comment
        if disk or first or not count or count != total or end > len(data):
            continue
        if start < 0 or not data.startswith(b'PK\x03\x04', start):
            continue
        if size < 46 * count or not data.startswith(b'PK\x01\x02', pos - size):
            continue
        # 注释本身也可能包含 EOCD 签名。只在内存副本中去掉注释。
        yield start, end, data[start:pos + EOCD.size - 2] + b'\0\0'


def is_config(info):
    parts = info.orig_filename.replace('\\', '/').split('/')
    return (parts[-1].lower() == 'vrpcfg.cfg'
            and all(p not in ('', '.', '..') and ':' not in p and '\0' not in p for p in parts)
            and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG))


def sysname(cfg):
    text = cfg.decode('utf-8-sig', errors='replace')
    match = re.search(r'^[ \t]*sysname[ \t]+(\S+)', text, re.I | re.M)
    return match.group(1) if match else None


def scan(source, out=None):
    data = source.read_bytes()
    if out is not None:
        out.mkdir(mode=0o700, parents=True, exist_ok=False)
    candidates = []
    warnings = []
    startup = None
    try:
        boot, spans = startup_archive(data)
    except ValueError:
        # 未知布局仍保留只读取证能力，绝不据此推断启动项。
        boot, spans = None, []

    def sources():
        for start, end, raw in archives(data):
            yield start, end, raw, spans == [(start, end)] and raw == boot
        if boot and (len(spans) > 1 or spans[0][1] - spans[0][0] != len(boot)):
            yield spans[0][0], spans[-1][1], boot, True

    for start, end, raw, selected in sources():
        try:
            archive = zipfile.ZipFile(io.BytesIO(raw))
        except ZIP_ERRORS as exc:
            warnings.append(f'[{start},{end}) ZIP 损坏 {exc}')
            continue
        with archive:
            for info in archive.infolist():
                if not is_config(info):
                    continue
                if (info.file_size > MAX_CFG or info.compress_type not in
                        (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    warnings.append(f'[{start},{end}) 配置超过 8 MiB 或压缩方式不支持')
                    continue
                try:
                    cfg = archive.read(info)
                    if len(cfg) != info.file_size:
                        raise zipfile.BadZipFile('配置长度不符')
                except ZIP_ERRORS as exc:
                    warnings.append(f'[{start},{end}) 配置读取失败 {exc}')
                    continue
                name = f'candidate-{len(candidates) + 1:03d}.cfg'
                if out is not None:
                    with (out / name).open('xb') as f:
                        f.write(cfg)
                candidates.append({
                    'start': start, 'end': end, 'member': info.orig_filename,
                    'file': name, 'size': len(cfg), 'sysname': sysname(cfg),
                    'sha256': hashlib.sha256(cfg).hexdigest(),
                    'zip_sha256': hashlib.sha256(raw if selected else memoryview(data)[start:end]).hexdigest(),
                })
                if selected:
                    startup = name
                    candidates[-1]['spans'] = spans
    return {'source': str(source), 'source_sha256': hashlib.sha256(data).hexdigest(),
            'range': '[start,end)', 'active': None, 'startup': startup,
            'candidates': candidates, 'warnings': warnings}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('efz', type=Path)
    parser.add_argument('-o', '--out', type=Path, help='新建目录，导出配置原始字节和 manifest.json')
    parser.add_argument('--json', action='store_true', help='在标准输出打印 manifest')
    args = parser.parse_args(argv)
    try:
        result = scan(args.efz, args.out)
        manifest = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
        if args.out is not None:
            with (args.out / 'manifest.json').open('x', encoding='utf-8') as f:
                f.write(manifest)
    except OSError as exc:
        parser.error(str(exc))
    if args.json:
        print(manifest, end='')
    else:
        print(f"共 {len(result['candidates'])} 份候选，活跃配置未知。ZIP 字节区间左闭右开。")
        if result['startup']:
            print(f"启动目录指向 {result['startup']}，分段位置见 JSON 的 spans。")
        for item in result['candidates']:
            print(f"{item['file']} [{item['start']},{item['end']}) "
                  f"sysname={item['sysname']!r} sha256={item['sha256']}")
        for warning in result['warnings']:
            print(repr(warning), file=sys.stderr)
    return 0 if result['candidates'] else 1


if __name__ == '__main__':
    sys.exit(main())
