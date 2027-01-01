"""Check saved SDF and ERC evidence without opening the desktop or running OCR."""
import re

from .evidence_io import EvidenceMissing, digest


def _summary_count(compact, *, legacy):
    suffix = r'(?:found)?' if legacy else 'found'
    match = re.fullmatch(r'(no|[0-9]+)ercerrors?' + suffix + r'[.。，·]?', compact)
    if match:
        return 0 if match[1] == 'no' else int(match[1])


def erc_count(text, *, legacy=False):
    """Read one complete summary. Legacy controls can omit the trailing 'found'."""
    counts = []
    for line in text.splitlines():
        compact = re.sub(r'\s+', '', line.casefold())
        if re.match(r'[uü]ndriven[:：]', compact):
            raise ValueError('ERC 报告未驱动的引脚，请核对 erc.png')
        if re.fullmatch(r'ercerrors?found[.。，·]?', compact):
            raise ValueError('ERC 报告错误，未给出数量，请核对 erc.png')
        count = _summary_count(compact, legacy=legacy)
        if count is not None:
            counts.append(count)
        elif 'ercerror' in compact:
            raise EvidenceMissing('ERC 汇总行不完整，请核对原文')
    if len(counts) != 1:
        raise EvidenceMissing('ERC 未读到明确的错误数，请检查 erc.png')
    return counts[0]


def parse_erc(text):
    count = erc_count(text)
    if count:
        raise ValueError(f'ERC 报告 {count} 个错误')
    return count


def inspect_sdf(project, sch, report, start):
    from .stm32 import arm_device
    from core.sdf_verifier import parse_sdf_file, verify_sdf_against_schematic
    path = project.with_suffix('.SDF')
    if not path.is_file() or path.stat().st_mtime_ns < start - 20_000_000:
        raise EvidenceMissing('未找到本轮导出的新 SDF')
    sdf = parse_sdf_file(path)
    if sdf.design.casefold() != project.name.casefold():
        raise EvidenceMissing(f'SDF Design 不匹配 {sdf.design!r}')
    result = verify_sdf_against_schematic(sch, path, strict=False)
    supplies = {}
    singles = {}
    unresolved = []
    unbonded = []
    # A package can contain multiple gates. Comparing only the base ref hides a swapped unit.
    for raw in sdf.parts:
        ref, _, unit = raw.partition(':')
        inst = sch.components.get(ref)
        if inst and (unit or 'A') != inst.part:
            raise ValueError(f'SDF 子件不符 {raw}，预期 {ref}:{inst.part}')
        if inst and arm_device(inst.device):
            if sdf.parts[raw] != inst.device:
                raise ValueError(f'SDF 型号不符 {raw}')
            for key in ('PROGRAM', 'PACKAGE', 'OSC', 'CLOCK_SCALE'):
                if key in inst.properties and inst.properties[key] != sdf.properties[raw].get(key):
                    raise ValueError(f'SDF {raw}.{key} 不符')
    for net, entries in sdf.nets.items():
        if any(kind in ('PT', 'PR') for _, kind, _ in entries):
            supplies[net] = entries
        elif len(entries) == 1:
            singles[net] = entries[0]
        for raw, kind, pin in entries:
            if kind in ('PR', 'PT', 'GT', 'IT', 'OT'):
                continue
            ref, _, unit = raw.partition(':')
            if ref not in sch.components or not pin or raw not in sdf.parts:
                unresolved.append([net, raw, kind, pin])
                continue
            fp = sch.components[ref].footprint
            if pin in getattr(fp, 'unavailable_pins', ()) and len(entries) == 1:
                unbonded.append(f'{raw}.{pin}')
                singles.pop(net, None)
                continue
            if pin in fp.hidden_power_pins or pin in fp.hidden_power_pins.values():
                continue
            try:
                fp.get_pin(pin, part=unit or 'A')
            except KeyError:
                unresolved.append([net, raw, kind, pin])
    report['sdf'] = dict(file=path.name, sha256=digest(path), design=sdf.design,
                         summary=result.summary_line, missing=[sorted(x) for x in result.missing_nets],
                         supplies=supplies, singlePins=singles, unresolved=unresolved, unbonded=sorted(unbonded),
                         hiddenPowerPins={r: c.footprint.hidden_power_pins for r, c in sch.components.items()
                                          if c.footprint.hidden_power_pins},
                         extra=[sorted(x) for x in result.extra_nets], exportedAtNs=path.stat().st_mtime_ns)
    if not result.matched:
        raise ValueError(result.summary_line)
    if unresolved:
        raise EvidenceMissing(f'SDF 含未解析端点 {unresolved}')
    return result


def _erc_pixels(image):
    """Read the 8.17.02 text viewer from its own printed alphabet, without a reference bitmap."""
    from PIL import Image

    with Image.open(image) as src:
        if src.width < 640 or src.height < 310:
            raise EvidenceMissing('ERC 原图尺寸不足')
        ink = src.convert('L').point(lambda v: int(v < 154))
    # At 100% DPI the viewer uses 8 px cells and a 17 px baseline interval.
    bounds = ink.crop((15, 37, 220, 55)).getbbox()
    if not bounds:
        raise EvidenceMissing('ERC 缺少版本行')
    left, top = 15 + bounds[0] - 1, 37 + bounds[1]

    def cells(line, width):
        y = top + 17 * line
        return [ink.crop((x, y, x + 8, y + 10)).tobytes() for x in range(left, left + 8 * width, 8)]

    # Only train from known labels, never from the result or wiring diagnostics.
    headers = {0: '#I:ISIS Release 8.17.02 (Build 37159) (C) Labcenter Electronics 1990- 2024.',
               1: '#I:Compiling design ', 4: 'ELECTRICAL RULES CHECK', 6: 'Design:',
               7: 'Doc. no.:', 8: 'Revision:', 9: 'Author:', 10: 'Created:', 11: 'Modified:'}
    alphabet = {}
    for row, label in headers.items():
        for char, shape in zip(label, cells(row, len(label))):
            if char not in '012345789 ERCerorsfound.AI:':
                continue
            if alphabet.setdefault(char, shape) != shape:
                raise EvidenceMissing('ERC 页眉字形不一致')
    if len(set(alphabet.values())) != len(alphabet) or any(alphabet[' ']):
        raise EvidenceMissing('ERC 页眉字形重叠')
    # 6 is absent from the release string. Accept a new digit only if it recurs
    # in numeric date fields and is the sole missing member of the decimal alphabet.
    dates = [cells(i, 20)[10:] for i in (10, 11)]
    digits = {alphabet[c] for c in '012345789'}
    if all(row[4] == row[7] == dates[0][4] and row[4] not in digits for row in dates):
        extra = [shape for row in dates for j, shape in enumerate(row) if j not in (4, 7) and shape not in digits]
        if len(extra) > 1 and len(set(extra)) == 1 and extra[0] not in alphabet.values() and extra[0] != dates[0][4]:
            alphabet['6'] = extra[0]
    # The N of the independent Netlist heading is also present twice in <NONE>.
    for row in (7, 8, 9):
        label = cells(row, 16)[10:]
        if label[1] == label[3] and label[4] == alphabet['E'] and label[1] not in alphabet.values():
            alphabet['N'] = label[1]
            break
    table = {shape: c for c, shape in alphabet.items()}
    summaries, warnings = [], []
    for row in range(12, (ink.height - 40 - top) // 17):
        y = top + 17 * row
        line = ''.join(table.get(shape, '?') for shape in cells(row, 42)).rstrip()
        if re.fullmatch(r'\?ARNIN\?:.*', line):
            warnings.append(y)
        if 'ERC error' in line:
            summaries.append((line, y))
    if len(summaries) != 1:
        raise EvidenceMissing('ERC 汇总行缺失或不唯一')
    line, y = summaries[0]
    return dict(line=line, box=[left, y, left + len(line) * 8, y + 10], warningRows=warnings,
                calibratedDigits=''.join(c for c in '0123456789' if c in alphabet))


def review_erc(image, text_path):
    """Read-only, separate from Windows OCR. Never manufacture a missing count."""
    text = text_path.read_text(encoding='utf-8-sig')
    data = dict(imageSha256=digest(image), textSha256=digest(text_path), status='untested',
                method='8.17.02 viewer glyphs', numericCount=None)
    try:
        if re.search(r'^[uü]ndriven[:：]', re.sub(r'[^\S\n]', '', text.casefold()), re.M):
            raise ValueError('ERC 报告未驱动的引脚，请核对 erc.png')
        data.update(_erc_pixels(image))
        match = re.fullmatch(r'(No|[0-9]+) ERC errors? found\.', data['line'])
        if not match:
            raise EvidenceMissing('ERC 原图未读到明确的错误数，请核对汇总行')
        if match[1].isdigit():
            data['numericCount'] = int(match[1])
        else:
            data['explicitNo'] = True
        count = parse_erc(data['line'])
        # Keep explicit No separate from numeric evidence. An OCR contradiction
        # must not turn a multi-digit error or an obscured prefix into a pass.
        for line in text.splitlines():
            raw = _summary_count(re.sub(r'\s+', '', line.casefold()), legacy=True)
            if raw is not None and raw != count:
                raise EvidenceMissing('ERC 原图与 Windows OCR 数量冲突')
        data.update(status='pass', errors=count)
    except EvidenceMissing as exc:
        data['reason'] = str(exc)
    except ValueError as exc:
        data.update(status='fail', reason=str(exc))
    return data
