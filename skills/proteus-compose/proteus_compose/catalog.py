"""从本地 DEVICE LIBRARY 查询器件。只读库声明，不加载模型或启动 Proteus。"""

from __future__ import annotations

import csv
from hashlib import sha256
import os
from pathlib import Path
import re
import struct
import sys

from .pipeline import EvidenceMissing, ROOT


_PAGE = 25
_MAX_PAGE = 100
_MAX_TEXT = 256 * 1024
_MODEL_KEYS = {'ACTIVE', 'MODEL', 'MODFILE', 'MODDLL', 'DLL', 'ITFMOD', 'PRIMITIVE', 'PRIMTYPE', 'SUBCKT'}


def register(sub):
    search = sub.add_parser('search', help='按型号检索本地器件库，保留跨库同名项')
    search.add_argument('query', metavar='QUERY', help='忽略大小写的型号子串，* 列出全部')
    search.add_argument('--limit', type=int, default=_PAGE, help=f'每页 1–{_MAX_PAGE} 项，默认 {_PAGE}')
    search.add_argument('--offset', type=int, default=0, help='跳过的条目数，默认 0')
    device = sub.add_parser('device', help='精确查询器件的引脚、封装、属性和模型声明')
    device.add_argument('name', metavar='NAME', help='完整型号，忽略大小写')
    device.add_argument('--package', help='选择库内的 *PINOUT 封装表')
    for parser in (search, device):
        parser.add_argument('--library', type=Path, help='器件库目录或单个 .LIB，默认使用 PROTEUS_HOME 下的库')
        parser.add_argument('-o', '--output', type=Path, help='输出 JSON 路径')


def _engine():
    # 静态命令和 --help 不应触发扫描器的本机安装目录探测。
    sys.path.insert(0, str(ROOT / 'vendor/proteus-auto'))
    try:
        from core import lib_scanner
        return lib_scanner
    finally:
        sys.path.pop(0)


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


def _libraries(path):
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
        if not header.startswith(b'DEVICE LIBRARY'):
            continue  # 同一目录还会有 SYSTEM.LIB、封装库等。
        # 扫描器会按容量一次读取索引，截断或损坏的容量须在分配前拦住。
        if len(header) < 32 or 32 + 80 * struct.unpack_from('<I', header, 20)[0] > file.stat().st_size:
            raise EvidenceMissing(f'{file} 的 DEVICE LIBRARY 索引截断')
        devices.append(file)
    if not devices:
        if files and (path.is_file() or any(p.name.upper() != 'SYSTEM.LIB' for p in files)):
            raise EvidenceMissing(f'{path} 未读到 DEVICE LIBRARY 索引')
        raise OSError(f'{path} 下缺少 .LIB 器件库')
    return devices


def _scanner(engine, files):
    directory = files[0].parent

    class SelectedFiles:
        """让扫描器原有的 *.LIB 索引逻辑只看到已选文件，兼容大小写敏感的卷。"""

        def glob(self, pattern):
            return files

        def __truediv__(self, name):
            return directory / name

    class Scanner(engine.ProteusLibScanner):
        def _load_system_symbols(self):
            # 查询不输出几何，避免把缺少 SYSTEM.LIB 时的默认引脚长度当成观测值。
            pass

        def _index_all_device_libraries(self):
            self.lib_dir = SelectedFiles()
            super()._index_all_device_libraries()
            self.lib_dir = directory

    scanner = Scanner(directory)
    for path in files:
        if path.name not in scanner._dev_lib_indexes:
            raise OSError(f'扫描器未能读取器件库 {path}')
    return scanner


def _matches(scanner, query, *, exact):
    key = '' if query == '*' and not exact else query.casefold()

    def rank(item):
        name, library, _ = item
        value = name.casefold()
        return value != key, not value.startswith(key), value, library.casefold(), name, library

    # _name_to_lib 会按库优先级折叠同名项，查询必须保留每个实际来源。
    matches = []
    for library, entries in scanner._dev_lib_indexes.items():
        for name, offset in entries.items():
            if name.startswith('['):  # [PINOUT] 是引脚表，不是独立器件。
                continue
            value = name.casefold()
            if key in value and (not exact or value == key):
                matches.append((name, library, offset))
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


def execute(args, report):
    report['stage'] = 'arguments'
    exact = args.command == 'device'
    query = (args.name if exact else args.query).strip()
    requested = args.package.strip().upper() if exact and args.package is not None else None
    if not query or requested == '':
        raise ValueError('型号、检索词或 --package 不能为空')
    if not exact and (not 1 <= args.limit <= _MAX_PAGE or args.offset < 0):
        raise ValueError(f'--limit 须在 1–{_MAX_PAGE} 之间，--offset 须为非负数')

    report['stage'] = 'library'
    engine = _engine()
    path = _path(args.library, engine)
    inputs = report.setdefault('inputs', {})
    inputs.update(library=str(path), scanner=str(Path(engine.__file__).resolve()))
    if exact:
        inputs.update(name=query, package=requested)
    else:
        inputs.update(query=query, limit=args.limit, offset=args.offset)
    files = _libraries(path)
    inputs['libraryCount'] = len(files)
    scanner = _scanner(engine, files)
    report['stage'] = 'lookup'
    matches = _matches(scanner, query, exact=exact)
    if not exact:
        rows = _page(scanner, matches, args.offset, args.limit)
        end = args.offset + len(rows)
        report['result'] = dict(query=query, total=len(matches), count=len(rows), matches=rows,
                                offset=args.offset, limit=args.limit, nextOffset=end if end < len(matches) else None)
        return

    candidates = _page(scanner, matches, 0, _PAGE)
    if len(matches) != 1:
        report['result'] = dict(name=query, total=len(matches), candidates=candidates)
        if not matches:
            raise ValueError(f'{path} 未找到型号 {query!r}，请用 search 检索完整型号')
        names = ', '.join(row['library'] for row in candidates)
        raise ValueError(f'{query!r} 有 {len(matches)} 个同名候选 {names}，请用 --library 指定单个 .LIB')
    report['stage'] = 'device'
    report['result'] = _details(scanner, engine, candidates[0], requested, inputs)
