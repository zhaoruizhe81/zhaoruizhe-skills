"""从本地 DEVICE LIBRARY 查询器件。只读库声明，不加载模型或启动 Proteus。"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import struct

from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest
from .runtime import ensure_bundled_core



_PAGE = 25
_MAX_PAGE = 100
_MAX_TEXT = 256 * 1024
_MODEL_KEYS = {'ACTIVE', 'MODEL', 'MODFILE', 'MODDLL', 'DLL', 'ITFMOD', 'PRIMITIVE', 'PRIMTYPE', 'SUBCKT'}


def register(sub):
    search = add_command(sub, 'search')
    search.add_argument('query', metavar='QUERY', help='忽略大小写的型号子串，* 列出全部')
    search.add_argument('--limit', type=int, default=_PAGE, help=f'每页 1–{_MAX_PAGE} 项，默认 {_PAGE}')
    search.add_argument('--offset', type=int, default=0, help='跳过的条目数，默认 0')
    device = add_command(sub, 'device')
    device.add_argument('name', metavar='NAME', help='完整型号，忽略大小写')
    device.add_argument('--package', help='选择库内的 *PINOUT 封装表')
    for parser in (search, device):
        parser.add_argument('--library', type=Path, help='器件库目录或单个 .LIB，默认使用 PROTEUS_HOME 下的库')
        parser.add_argument('--index', type=Path, help='读取 library-index 导出的离线索引，可用 --library 复核源库')
        parser.add_argument('--index-library', help='只查询索引中指定的 .LIB 文件名')
        parser.add_argument('-o', '--output', type=Path, help='输出 JSON 路径')


def _engine():
    # 静态命令和 --help 不应触发扫描器的本机安装目录探测。
    ensure_bundled_core()
    from core import lib_scanner
    return lib_scanner


def _path(library, engine):
    home = os.environ.get('PROTEUS_HOME')
    if library is None:
        return (Path(home) / 'DATA/LIBRARY' if home else Path(engine.DEFAULT_LIB_DIR)).resolve()
    path = library.resolve()
    if path.suffix.lower() == '.lib' and not path.exists() and path.parent.is_dir():
        matches = [p for p in path.parent.iterdir() if p.name.casefold() == path.name.casefold() and p.is_file()]
        if len(matches) > 1:
            raise ValueError(f'库名 {path.name!r} 忽略大小写后有多个匹配，请指定精确文件名')
        if matches:
            return matches[0]
    return path


def _libraries(path, limits=None):
    if path.is_dir():
        files = [p for p in path.iterdir() if p.suffix.lower() == '.lib' and p.is_file()]
    elif not path.is_file():
        raise OSError(f'找不到器件库 {path}，请指定 --library 或设置 PROTEUS_HOME')
    elif path.suffix.lower() != '.lib':
        raise ValueError(f'--library 需要目录或 .LIB 文件，实际为 {path}')
    else:
        files = [path]

    devices = []
    for file in sorted(files):
        with file.open('rb') as stream:
            header = stream.read(32)
        info = file.stat()
        attributes = getattr(info, 'st_file_attributes', 0)
        if limits is not None and (file.name.startswith('.') or attributes & stat.FILE_ATTRIBUTE_HIDDEN):
            limits.append(dict(library=file.name, reason='hiddenFile', scannedAsDevice=header.startswith(b'DEVICE LIBRARY')))
        if limits is not None and attributes & stat.FILE_ATTRIBUTE_COMPRESSED:
            limits.append(dict(library=file.name, reason='filesystemCompression'))
        if not header.startswith(b'DEVICE LIBRARY'):
            if limits is not None:
                kind = next((fmt for signature, fmt in ((b'PK\x03\x04', 'zip'), (b'\x1f\x8b', 'gzip'),
                            (b'\x28\xb5\x2f\xfd', 'zstd'), (b'\xfd7zXZ\0', 'xz')) if header.startswith(signature)), None)
                reason = 'compressedContainer' if kind else 'notDeviceLibrary' if header else 'emptyFile'
                item = dict(library=file.name, reason=reason, header=header[:16].hex(), bytes=info.st_size)
                if kind:
                    item.update(format=kind, coverageGap=True)
                elif header and not header.startswith((b'SYMBOL LIBRARY', b'PACKAGE LIBRARY')):
                    item.update(reason='unknownLibraryFormat', coverageGap=True)
                limits.append(item)
            continue  # 同一目录还会有 SYSTEM.LIB、封装库等。
        # 先校验完整槽区长度，截断的器件库可能隐藏同名候选。
        if len(header) < 32 or 32 + 80 * struct.unpack_from('<I', header, 20)[0] > info.st_size:
            raise EvidenceMissing(f'{file} 的 DEVICE LIBRARY 索引截断')
        devices.append(file)
    if not devices:
        if files and (path.is_file() or any(p.name.upper() != 'SYSTEM.LIB' for p in files)):
            raise EvidenceMissing(f'{path} 未读到 DEVICE LIBRARY 索引')
        raise OSError(f'{path} 下缺少 .LIB 器件库')
    return devices


def library_summary(library):
    """Resolve and validate the same device libraries used for live queries."""
    path = _path(library, _engine())
    return path, len(_libraries(path))


def _device_slots(path, limits):
    # The engine's default map silently skips I/O errors and overwrites equal names.
    # Keep distinct (library, name, offset) triples, including unreadable device records.
    with path.open('rb') as stream:
        header = stream.read(32)
        if len(header) != 32 or not header.startswith(b'DEVICE LIBRARY'):
            raise EvidenceMissing(f'{path} 库文件头已变化')
        # Like the bundled scanner, only use the capacity. The two words after it are opaque.
        version, capacity, word24, word28 = struct.unpack_from('<4I', header, 16)
        size = os.fstat(stream.fileno()).st_size
        if 32 + capacity * 80 > size:
            raise EvidenceMissing(f'{path} DEVICE LIBRARY 索引截断')
        count = 0
        for start in range(0, capacity, 4096):
            length = min(4096, capacity - start) * 80
            block = stream.read(length)
            if len(block) != length:
                raise EvidenceMissing(f'{path} 索引在槽 {start} 处截断')
            for raw, offset in struct.iter_unpack('<64sI12x', block):
                if raw[0]:
                    count += 1
                    yield raw.split(b'\0', 1)[0].decode('latin1'), offset
        if not count:
            tail = size - 32 - capacity * 80
            gap = bool(tail or version >> 16 or word24 or word28)
            limits.append(dict(library=path.name, reason='noReadableSlots' if gap else 'emptyDeviceIndex',
                               coverageGap=gap, versionWord=version, capacity=capacity, word24=word24, word28=word28,
                               nonemptySlots=0, trailingBytes=tail, visibility='unknown', compression='unknown'))


def _scanner(engine, files, limits=None):
    if limits is None:
        limits = []

    class Scanner(engine.ProteusLibScanner):
        def _load_system_symbols(self):
            # 查询不输出几何，避免把缺少 SYSTEM.LIB 时的默认引脚长度当成观测值。
            pass

        def _index_all_device_libraries(self):
            self.catalog_rows = []
            self.ambiguous_links = set()
            for path in files:
                entries = self._dev_lib_indexes[path.name] = {}
                seen = set()
                repeated = 0
                for name, offset in _device_slots(path, limits):
                    if (name, offset) in seen:
                        repeated += 1
                        continue
                    seen.add((name, offset))
                    if not name.startswith('['):
                        self.catalog_rows.append((name, path.name, offset))
                    elif name in entries:
                        self.ambiguous_links.add((path.name, name))
                    entries.setdefault(name, offset)
                if repeated:
                    limits.append(dict(library=path.name, reason='duplicateSlots', count=repeated))

    return Scanner(files[0].parent)


def _coverage(limits, selected=None):
    gaps = [x['library'] for x in limits if x.get('coverageGap') and (not selected or x['library'] == selected)]
    return dict(scope='readableDeviceSlots', gaps=gaps, complete=not gaps)


def _matches(scanner, query, *, exact):
    return _select(scanner.catalog_rows, query, exact)


def _select(rows, query, exact):
    key = '' if query == '*' and not exact else query.casefold()

    def rank(item):
        name, library, _ = item
        value = name.casefold()
        return value != key, not value.startswith(key), value, library.casefold(), name, library

    # _name_to_lib 会按库优先级折叠同名项，查询必须保留每个实际来源。
    matches = [r for r in rows if (r[0].casefold() == key if exact else key in r[0].casefold())]
    matches.sort(key=rank)
    return matches


def _page(scanner, matches, offset, limit):
    return [dict(name=name, library=lib, path=str(scanner.lib_dir / lib), offset=pos)
            for name, lib, pos in matches[offset:offset + limit]]


def _record(data, offset, name):
    if len(data) < 32 or not data.startswith(b'DEVICE LIBRARY'):
        raise EvidenceMissing(f'读取 {name} 前库文件头已变化')
    index_end = 32 + 80 * struct.unpack_from('<I', data, 20)[0]
    if offset < index_end or offset + 4 > len(data):
        raise EvidenceMissing(f'{name} 索引指向无效位置 {offset}')
    size = struct.unpack_from('<I', data, offset)[0]
    if size < 4 or offset + size > len(data):
        raise EvidenceMissing(f'{name} 记录长度异常 @ {offset}，声明 {size} 字节')
    return data[offset:offset + size]


def _metadata(blob, name):
    if len(blob) < 28:
        raise EvidenceMissing(f'{name} DEVICE 头截断')
    pos, count = struct.unpack_from('<IH', blob, 4)
    if (not 28 <= pos <= len(blob) - 4 or struct.unpack_from('<I', blob, pos)[0] != len(blob) - pos - 4
            or not blob.startswith(b'{*DEVICE}', pos + 4) or blob.find(b'\0', pos + 4) != len(blob) - 1):
        raise EvidenceMissing(f'{name} DEVICE 属性区边界异常 @ {pos}')
    if count > 4096 or len(blob) - pos > _MAX_TEXT:
        raise EvidenceMissing(f'{name} 超出单器件查询上限，{count} 个引脚槽，属性区 {len(blob) - pos} 字节')

    sections = {key: {} for key in ('DEVICE', 'INDEX', 'PROPDEFS', 'COMPONENT')}
    pinouts = []
    section = None
    for line in blob[pos + 4:-1].decode('latin1').splitlines():
        line = line.strip().removeprefix('{').removesuffix('}').strip()
        if line.startswith('*'):
            section = line[1:].upper()
            match = re.fullmatch(r'PINOUT\s+(\S+)', section)
            if match:
                pinouts.append(match[1])
        elif section in sections and '=' in line:
            key, value = line.split('=', 1)
            key = key.strip().upper()
            if key in sections[section] and sections[section][key] != value.strip():
                raise EvidenceMissing(f'{name} 的 *{section} 中 {key} 有冲突的声明')
            sections[section][key] = value.strip()
    return count, sections, pinouts


def _definitions(raw):
    # 原样保留约束和枚举。库中 FLOAT,PNZ 等标记不等于实测或手册允许范围。
    definitions = {}
    for key, text in raw.items():
        item = definitions[key] = dict(raw=text)
        try:
            fields = next(csv.reader([text], skipinitialspace=True, strict=True))
        except csv.Error:
            continue
        if len(fields) >= 2:
            item.update(label=fields[0], type=fields[1].strip())
            if key == 'PACKAGE' and fields[1].strip().upper() == 'PACKAGE' and len(fields) >= 3:
                if fields[2].strip() == str(len(fields) - 3):
                    item['choices'] = [value.strip() for value in fields[3:]]
    return definitions


def _package(requested, default, declared, pinouts, name):
    if requested is not None:
        if requested not in pinouts:
            raise ValueError(f'{name} 未找到封装表 {requested!r}，内嵌 *PINOUT 共 {len(pinouts)} 项 {pinouts[:_PAGE]}')
        return requested, '--package'
    if default:
        if default not in pinouts:
            raise EvidenceMissing(f'{name} 缺少扫描器指定的封装表 {default}')
        return default, 'scanner.DEFAULT_PACKAGES'
    if declared and declared.upper() in pinouts:
        return declared.upper(), '*COMPONENT.PACKAGE'
    return None, None


def _linked_pinout(data, entries, linked, library, name):
    key = f'[{linked}]'
    if key not in entries:
        raise EvidenceMissing(f'{library} 缺少 {name} 引用的 {key} 引脚表')
    table = _record(data, entries[key], key)
    if len(table) > _MAX_TEXT or table.find(b'\0', 4) != len(table) - 1:
        raise EvidenceMissing(f'{library} 中 {key} 引脚表截断或过大')
    title = table[4:-1].split(b'\n', 1)[0].strip().decode('latin1')
    if title.split(maxsplit=1) != ['*PINOUT', linked]:
        raise EvidenceMissing(f'{library} 中 {key} 引脚表名称不符，读到 {title[:100]!r}')
    parts = re.search(rb'^ELEMENTS=(\d+)', table[4:], re.M)
    if parts and (len(parts[1]) > 3 or not 1 <= int(parts[1]) <= 256):
        raise EvidenceMissing(f'{library} 中 {key} 单元数超出查询范围')
    return dict(name=key, offset=entries[key], bytes=len(table), sha256=sha256(table).hexdigest())


def _model(sections, directory):
    declarations = [dict(section=section, key=k, value=v) for section in ('DEVICE', 'COMPONENT')
                    for k, v in sections[section].items() if k in _MODEL_KEYS]
    locations = [directory]
    if directory.name.upper() == 'LIBRARY':
        locations.append(directory.parent / 'MODELS')
        if directory.parent.name.upper() == 'DATA':
            locations.extend([directory.parent.parent / 'MODELS', directory.parent.parent / 'BIN'])
    roots = [p for p in locations if p.is_dir()]
    files = []
    for field in declarations:
        if field['key'] not in ('MODFILE', 'MODDLL', 'DLL'):
            continue
        name = field['value'].strip('"')
        row = dict(**field, paths=[])
        files.append(row)
        if not name or name.upper() == 'NULL' or re.search(r'[/\\:*?<>|]', name) or name in ('.', '..'):
            row.update(status='untested', reason='仅核对本地文件名')
            continue
        # 无扩展名时只列同名候选，实际加载情况仍待运行验证。
        suffix = '.mdf' if field['key'] == 'MODFILE' else '.dll'
        candidate = name if Path(name).suffix else name + suffix
        for root in roots:
            row['paths'].extend(sorted(str(p) for p in root.iterdir()
                                       if p.name.casefold() == candidate.casefold() and p.is_file()))
        row.update(candidate=candidate, inferredExtension=candidate != name, exists=bool(row['paths']), status='checked')
    return dict(declarations=declarations, directories=list(map(str, roots)), files=files, execution='untested')


def _pins(fp):
    if fp.elements > 1:
        for part, numbers in fp.subpart_pins.items():
            missing = [p.name for p in fp.visible_pins() if not numbers.get(p.name)]
            if missing:
                raise EvidenceMissing(f'{fp.name} 的单元 {part} 缺少引脚号 {missing[:_PAGE]}')
    pins = []
    for pin in fp.pins:
        row = dict(name=pin.name, number=pin.number, type=pin.pin_type_name, typeCode=pin.pin_type,
                   hidden=pin.hidden, unavailable=pin.name in fp.unavailable_pins, symbol=pin.pin_symbol)
        if pin.name in fp.package_pins:
            row['numbers'] = list(fp.package_pins[pin.name])
        pins.append(row)
    names = {p.name for p in fp.pins}
    for key, number in fp.hidden_power_pins.items():
        if key not in names:
            pins.append(dict(name=key, number=number, type='POWER', hidden=True, unavailable=False, source=fp.pinout_name))
    return pins


def _details(scanner, engine, match, requested, inputs):
    name, library, offset = match['name'], match['library'], match['offset']
    entries = scanner._dev_lib_indexes[library]
    inputs['libraryFile'] = match['path']
    data = scanner._get_lib_bytes(library)
    inputs['librarySha256'] = sha256(data).hexdigest()
    blob = _record(data, offset, name)
    count, sections, pinouts = _metadata(blob, name)
    header, defaults = sections['DEVICE'], sections['COMPONENT']
    declared = defaults.get('PACKAGE')
    package, origin = _package(requested, engine.DEFAULT_PACKAGES.get(name.upper()), declared, pinouts, name)
    source = dict(path=match['path'], offset=offset, bytes=len(blob), sha256=sha256(blob).hexdigest(),
                  fields=dict(properties='*COMPONENT', propertyDefinitions='*PROPDEFS', index='*INDEX',
                              pins='DEVICE.$PIN', hidden='ProteusLibScanner',
                              number=f'*PINOUT {package}' if package else 'DEVICE.$PIN'))
    linked = header.get('PINOUT')
    if linked:
        if (library, f'[{linked}]') in scanner.ambiguous_links:
            raise EvidenceMissing(f'{library} 中 {name} 的封装表 [{linked}] 存在多个偏移')
        source['pinout'] = _linked_pinout(data, entries, linked, library, name)
        source['fields']['subpartPins'] = source['pinout']['name']

    try:
        # 按索引偏移读取，绕开 scan_device 对 POWER、GND、DCLOCK 的内建替代和同名优先级。
        fp = scanner._parse_device_entry(name, library, data, offset, entries, package)
    except (ValueError, struct.error) as exc:
        raise EvidenceMissing(f'{library} 中 {name} 的引脚或封装表解析失败，{exc}') from exc
    if len(fp.pins) != count or not count:
        raise EvidenceMissing(f'{library} 中 {name} 声明 {count} 个引脚槽，扫描器读到 {len(fp.pins)} 个')
    if linked and fp.pinout_name != linked:
        raise EvidenceMissing(f'{library} 中 {name} 的引脚表 {linked} 未被扫描器识别')

    return dict(name=name, library=library, source=source, prefix=header.get('PREFIX'),
                description=sections['INDEX'].get('DESC'), index=sections['INDEX'],
                package=dict(declared=declared, pinouts=pinouts, selected=package, source=origin),
                pins=_pins(fp), elements=fp.elements, subpartPins=fp.subpart_pins, ncPads=list(fp.nc_pads),
                properties=defaults, propertyDefinitions=_definitions(sections['PROPDEFS']),
                model=_model(sections, scanner.lib_dir))


def _fingerprints(files):
    result = {}
    for file in files:
        with file.open('rb') as stream:
            header = stream.read(32)
            stamp = sha256(header)
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                stamp.update(block)
        result[file.name] = dict(sha256=stamp.hexdigest(), versionWord=struct.unpack_from('<I', header, 16)[0],
                                 bytes=file.stat().st_size)
    return result


def _signature(index):
    return sha256(json.dumps(index, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def export_index(args, report):
    """Export the exact names requested, including every library and embedded pinout."""
    from .validation import require

    report['stage'] = 'library'
    engine = _engine()
    path = _path(args.library, engine)
    limits = []
    files = _libraries(path, limits)
    stamps = _fingerprints(files)
    scanner = _scanner(engine, files, limits)
    names = list(dict.fromkeys(n.strip().casefold() for n in args.names))
    require(all(names) and '*' not in names, '请指定完整型号')
    report['inputs'].update(names=names, library=str(path), scannerSha256=digest(Path(engine.__file__)))
    report['inputs']['coverage'] = coverage = _coverage(limits)
    report['stage'] = 'lookup'
    records = []
    missing = []
    for query in names:
        matches = _matches(scanner, query, exact=True)
        if not matches and coverage['gaps']:
            report['inputs']['libraryLimits'] = limits
            raise EvidenceMissing(f'可读槽中未找到型号 {query!r}，另有未覆盖的库，见 inputs.coverage.gaps')
        require(matches, f'未找到型号 {query!r}')
        usable = False
        for row in _page(scanner, matches, 0, len(matches)):
            meta = {}
            item = dict(match=row, packages={})
            records.append(item)
            try:
                default = item['default'] = _details(scanner, engine, row, None, meta)
            except (EvidenceMissing, ValueError) as exc:
                item['unavailable'] = str(exc)
                limits.append(dict(**row, reason='unsupportedDevice', detail=str(exc)))
                continue
            usable = True
            require(meta['librarySha256'] == stamps[row['library']]['sha256'], '扫描期间库文件变化')
            for pkg in default['package']['pinouts']:
                try:
                    item['packages'][pkg] = _details(scanner, engine, row, pkg, {})
                except (EvidenceMissing, ValueError) as exc:
                    item.setdefault('unavailablePackages', {})[pkg] = str(exc)
                    limits.append(dict(**row, reason='unsupportedPackage', package=pkg, detail=str(exc)))
        if not usable:
            missing.append(query)
    require(stamps == _fingerprints(_libraries(path)), '建索引期间器件库变化')
    index = dict(schemaVersion=1, generatedUtc=datetime.now(timezone.utc).isoformat(),
                 libraries=stamps, devices=records, limits=limits, scope=names, coverage=coverage,
                 scannerSha256=report['inputs']['scannerSha256'])
    report.update(result=index, indexSha256=_signature(index))
    if missing:
        raise EvidenceMissing(f'无可完整解析的候选 {missing}，请核对 result.limits 中的来源及封装')
    report.update(stage='complete')
    report['checks'].update(library='pass', execution='untested', calibration='untested')


def _read_index(path, report, library, selected):
    from .validation import read_json, require

    inputs = report.setdefault('inputs', {})
    inputs.update(indexSha256=digest(path), index=str(path))
    data = read_json(path)
    require(isinstance(data, dict) and data.get('command') == 'library-index' and data.get('exitCode') == 0
            and data.get('protocolVersion') == 1 and data.get('status') == 'pass', '需要成功的 library-index 报告')
    index = data.get('result')
    require(isinstance(index, dict) and index.get('schemaVersion') == 1 and data.get('indexSha256') == _signature(index)
            and digest(path) == inputs['indexSha256'], '器件索引版本或摘要不符')
    stamps = index.get('libraries')
    require(isinstance(stamps, dict) and isinstance(index.get('devices'), list), '索引缺少源库或器件')
    if library:
        require(_fingerprints(_libraries(library.resolve())) == stamps, '源库集合或摘要已变化，请重新导出索引')
    if selected:
        require(selected in stamps, '索引中没有指定的库文件')
    limits = index.get('limits', [])
    require(isinstance(limits, list) and all(isinstance(x, dict) and isinstance(x.get('library'), str) for x in limits),
            '器件库限制记录无效')
    inputs.update(generatedUtc=index.get('generatedUtc'), scope=index.get('scope'), libraryCount=len(stamps),
                  libraryLimits=limits, coverage=_coverage(limits, selected))
    report['source'] = 'index'
    report.setdefault('checks', {}).update(index='pass', sourceLibrary='pass' if library else 'untested',
                                           localModel='untested', execution='untested', calibration='untested')
    report['stage'] = 'lookup'
    records = {}
    for device in index['devices']:
        require(isinstance(device, dict) and isinstance(device.get('match'), dict), '索引记录不完整')
        row = device['match']
        key = (row.get('name'), row.get('library'), row.get('offset'))
        require(isinstance(key[0], str) and isinstance(key[1], str) and key[1] in stamps and type(key[2]) is int
                and key not in records, '源库、型号或偏移冲突')
        if not selected or key[1] == selected:
            records[key] = device
    return records, stamps


def index_summary(path, library=None):
    report = {}
    _read_index(path, report, library, None)
    return report['inputs'], report['checks']


def _indexed(report, query, requested, exact, *, index, library, selected, offset, limit):
    from .validation import require

    records, stamps = _read_index(index, report, library, selected)
    inputs = report['inputs']
    matches = _select(records, query, exact)
    if not matches and inputs['coverage']['gaps'] and selected:
        raise EvidenceMissing(f'{selected} 的器件槽未覆盖，请核对源库格式')
    if not exact:
        rows = [records[k]['match'] for k in matches[offset:offset + limit]]
        end = offset + len(rows)
        report['result'] = dict(query=query, total=len(matches), count=len(rows), matches=rows,
                                offset=offset, limit=limit, nextOffset=end if end < len(matches) else None)
        return
    if len(matches) != 1:
        report['result'] = dict(name=query, total=len(matches), candidates=[records[k]['match'] for k in matches[:_PAGE]])
        if not matches:
            raise ValueError(f'索引中未找到型号 {query!r}，请核对导出范围')
        if len({m[1] for m in matches}) == 1:
            raise ValueError('同一库内有多个同名记录，请核对候选偏移并更正源库')
        raise ValueError('型号有多个候选，请用 --index-library 指定单个 .LIB')
    report['stage'] = 'device'
    item = records[matches[0]]
    if item.get('unavailable') or requested in item.get('unavailablePackages', {}):
        raise EvidenceMissing(item.get('unavailable') or item['unavailablePackages'][requested])
    value = item.get('default') if requested is None else item.get('packages', {}).get(requested)
    require(isinstance(value, dict) and value.get('name') == matches[0][0] and value.get('library') == matches[0][1]
            and (requested is None or value.get('package', {}).get('selected') == requested),
            f'索引中缺少匹配的器件或封装 {requested!r}')
    inputs.update(librarySha256=stamps[value['library']]['sha256'], name=query, package=requested)
    value['model'].update(fileEvidence='exportHost', localFiles='untested', execution='untested', calibration='untested')
    report['result'] = value


def lookup(query, report, *, exact=True, package=None, library=None, index=None, index_library=None,
           offset=0, limit=_PAGE):
    """Query a local library or index, retaining provenance and ambiguous candidates."""
    report['stage'] = 'arguments'
    query = query.strip()
    requested = package.strip().upper() if exact and package is not None else None
    if not query or requested == '':
        raise ValueError('型号、检索词或 --package 不能为空')
    if not exact and (not 1 <= limit <= _MAX_PAGE or offset < 0):
        raise ValueError(f'--limit 须在 1–{_MAX_PAGE} 之间，--offset 须为非负数')

    report['stage'] = 'library'
    if index:
        return _indexed(report, query, requested, exact, index=index, library=library,
                        selected=index_library, offset=offset, limit=limit)
    if index_library:
        raise ValueError('--index-library 需要同时指定 --index')
    engine = _engine()
    path = _path(library, engine)
    inputs = report.setdefault('inputs', {})
    inputs.update(library=str(path), scanner=str(Path(engine.__file__).resolve()))
    if exact:
        inputs.update(name=query, package=requested)
    else:
        inputs.update(query=query, limit=limit, offset=offset)
    limits = []
    files = _libraries(path, limits)
    inputs['libraryCount'] = len(files)
    scanner = _scanner(engine, files, limits)
    if limits:
        inputs['libraryLimits'] = limits
        inputs['coverage'] = _coverage(limits)
    report['stage'] = 'lookup'
    matches = _matches(scanner, query, exact=exact)
    if not matches and inputs.get('coverage', {}).get('gaps') and (exact or path.is_file()):
        raise EvidenceMissing(f'可读槽中未找到型号 {query!r}，另有未覆盖的库，见 inputs.coverage.gaps')
    if not exact:
        rows = _page(scanner, matches, offset, limit)
        end = offset + len(rows)
        report['result'] = dict(query=query, total=len(matches), count=len(rows), matches=rows,
                                offset=offset, limit=limit, nextOffset=end if end < len(matches) else None)
        return

    candidates = _page(scanner, matches, 0, _PAGE)
    if len(matches) != 1:
        report['result'] = dict(name=query, total=len(matches), candidates=candidates)
        if not matches:
            raise ValueError(f'{path} 未找到型号 {query!r}，请用 search 检索完整型号')
        if len({m[1] for m in matches}) == 1:
            raise ValueError('同一库内有多个同名记录，请核对候选偏移并更正源库')
        names = ', '.join(row['library'] for row in candidates)
        raise ValueError(f'{query!r} 有 {len(matches)} 个同名候选 {names}，请用 --library 指定单个 .LIB')
    report['stage'] = 'device'
    report['result'] = _details(scanner, engine, candidates[0], requested, inputs)


def execute(args, report):
    sources = dict(library=args.library, index=getattr(args, 'index', None),
                   index_library=getattr(args, 'index_library', None))
    if args.command == 'device':
        return lookup(args.name, report, package=args.package, **sources)
    return lookup(args.query, report, exact=False, offset=args.offset, limit=args.limit, **sources)
