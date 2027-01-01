"""CM3 debug pane geometry and measured, fixed-size glyphs at 100% DPI."""
from .evidence_io import EvidenceMissing, sha
from .native_pixels import _DIGITS


def _clock(bar):
    if bar.size != (400, 15):
        raise EvidenceMissing('时间栏大小不同')
    pixels = bar.convert('RGB').load()

    def glyph(x, width=6):
        return int(''.join(str(int(pixels[i, y][1] < 156)) for y in range(3, 12)
                           for i in range(x, x+width)), 2)

    def number(x, count):
        variants = {0x1c48308631843f: 2, 0x1e492cf3cd349e: 0, 0xc49248c4b349e: 8,
                    0x1f04208410c208: 7, 0x1e49248c4b349e: 8, 0x1c4b24df0c349c: 9}
        digits = {**dict(zip(_DIGITS, range(10))), **variants}
        try:
            return int(''.join(str(digits[glyph(x+6*i)]) for i in range(count)))
        except KeyError as exc:
            raise EvidenceMissing(f'暂停时刻数字字形未校准 {exc.args[0]:#x}') from None

    return glyph, number


def breakpoint_time(bar, ref='U1'):
    # [Ux_CM3CORE] Digital breakpoint at time d.ddddms (dd.dddus elapsed)
    # Decode both independently displayed durations. The first rounds to 100 ns.
    bar = bar.convert('RGB')
    _, number = _clock(bar)
    label(bar, (0,0,13,15), '644d633b53442df443f3')
    label(bar, (19,0,202,15), '4b969fc2bdadcf3729c5')
    node = f'U{number(13,1)}'
    if node != ref:
        raise EvidenceMissing(f'断点消息位号 {node} 与目标 {ref} 不符')
    label(bar, (0,0,202,15), '45723907078646079b35' if node == 'U1' else 'b1eb3ceae3dc0fdcb674')
    label(bar, (235,0,254,15), 'b6c3431e6c758393055d')
    label(bar, (287,0,400,15), '6bb091166d38e7f0c5c0')
    for x in (208,266):
        label(bar, (x,0,x+3,15), '700d4ce8cd8341c78222')
    return dict(pausedNs=number(202,1)*1000000 + number(211,4)*100, resolutionNs=100,
                elapsedNs=number(254,2)*1000 + number(269,3), elapsedResolutionNs=1,
                status='Digital breakpoint', node=node)


def paused_ns(bar):
    glyph, number = _clock(bar)
    if glyph(0, 52) != int('1e084238f9e001118424481100111442408108011144260810901e224238f90'
                           '80103e4204810801022420481080106342c48110010413c78fde10', 16):
        raise EvidenceMissing('未见 PAUSED 标记')
    if glyph(58, 3) == 2 and number(52, 1) == 0:
        return number(61, 9)
    if (glyph(64, 3), glyph(79, 3), glyph(94, 3)) != (0x10002, 0x10002, 2):
        raise EvidenceMissing('暂停时刻格式未校准')
    h, m, s = (number(x, 2) for x in (52, 67, 82))
    if m >= 60 or s >= 60:
        raise EvidenceMissing('暂停时刻无效')
    return ((h*60+m)*60+s)*10**9 + number(97, 6)*1000


# Measured glyphs, including selected cells and alternate row backgrounds.
_REG = {0x799a3468d99e:'0', 0x71e0c183063f:'1', 0xf8102086183e:'2', 0x1871e2cfc306:'4',
        0xf9020781833c:'5', 0x789923ccd99e:'8', 0x30e162cf91e1:'A', 0x79860c18181e:'C',
        0xf99327ccd9be:'B', 0xfd8307cc1830:'F', 0xf8106380813e:'3', 0x3cc307ccc99e:'6'}
_RAM = {0xf0306086183e:'2', 0x71122448911c:'0', 0xf9b63c78db3e:'0', 0xf1020783877c:'5',
        0xf10207010238:'5', 0x71123c68d11c:'0', 0x71e0c183063f:'1', 0x799363c8d99e:'8',
        0xf0304381833c:'3', 0x187166cfc306:'4', 0x788307ccd91e:'6', 0xf83041060830:'7',
        0x711233e0831c:'9', 0x70e146cfb1c3:'A', 0x79040810301e:'C', 0x1f23468d1a77c:'D',
        0xf90207c81020:'F', 0x61408102043e:'1', 0xf0306381833c:'3', 0x798307ccd99e:'6',
        0x79912388991e:'8', 0x799333e0c33c:'9', 0xf1126788913e:'B', 0xfb060818383e:'C',
        0xf9020788103e:'E', 0xf1306186183e:'2', 0x1061448f8204:'4', 0xf1020703023c:'5'}


def number(frame, x, y, count, *, font=_REG, width=7, channel=0, threshold=138, decimal=False):
    pixels = frame.load()
    if font is _RAM:
        channel, threshold = 1, 165
    text = ''
    for i in range(count):
        left = x+i*width
        mask = 0
        for row in range(y, y+7):
            for col in range(left, left+width):
                mask = 2*mask + (pixels[col, row][channel] < threshold)
        if mask not in font:
            raise EvidenceMissing(f'未校准的字形 ({left},{y}) {mask:#x}')
        text += font[mask]
    if decimal:
        text = text.rstrip()
    if not text or ' ' in text:
        raise EvidenceMissing(f'数字缺失 ({x},{y})')
    return int(text, 10 if decimal else 16)


def label(frame, box, signature):
    if not sha(frame.crop(box).tobytes()).startswith(signature):
        raise EvidenceMissing(f'标签、遮挡或字体与校准帧不同 {box}')


def pane(windows, title, rect):
    hits = [w for w in windows if w['title'] == 'CM3\\'+title]
    if len(hits) != 1 or hits[0]['cls'] != 'QTool' or hits[0]['rect'] != rect:
        raise EvidenceMissing(f'缺少唯一且完整可见的 {title}')
    return hits[0]['hwnd']


def _title(frame, box, signatures):
    mask = bytes(level < 193 for level in frame.crop(box).getchannel('G').tobytes())
    if not sha(mask).startswith(signatures):
        raise EvidenceMissing(f'调试窗口标题或位号未识别 {box}')


REGISTERS = {
    'PC': (0, 33, 'f16732c5dc5d2423d17c'), 'MSP': (0, 132, 'a10db9f00f55694efd59'),
    'PSP': (112, 132, '393a697452762a793323'), 'LR': (112, 121, '7999d6d53ab7fda405ee'),
    **{f'R{i}': (112*(i//7), 55+11*(i%7), digest) for i, digest in enumerate((
        '3a533b02a3d9ccdd590f', '7e62da2cedd133d8a62d', '580ba97e1e258eef2a27', 'df50a4a94d511db426e4',
        'c0d04b4e1672c8cb87aa', 'ceb89c67947895222af1', '62cfeaa1b74908ad790e', 'c33a85ee5d26253dccd8',
        'eeb99b19d1122d9eabb9', '0a973e86717ba5b266e9', '67efa5a1ca6ae48d1fa8', 'ed533b0ac674d20c42a0',
        'f43ac9ba8096d3d62152'))}}


def default_rects(dual):
    rects = {}
    for ref, x in [('U1', 40), ('U2', 930)][:2 if dual else 1]:
        rects['Variables - '+ref] = [x, 112, x+870, 387]
        rects['Source Code - '+ref] = [x, 405, x+870, 940]
        rects['Registers - '+ref] = [x, 390, x+850, 590] if dual else [930, 108, 1780, 578]
        left = x if dual else 930
        rects['RAM at 0x20000000 - '+ref] = [left, 595, left+850, 935]
    return rects


def registers(frame, windows, ref='U1', *, dual=False, names=('PC', 'R4', 'MSP'), rects=None):
    title = 'Registers - '+ref
    rect = (rects if rects is not None else default_rects(dual))[title]
    pane(windows, title, rect)
    x, top = rect[:2]
    _title(frame, (x+7,top+6,x+115,top+24), '046e52c5ddb7388a2f7a' if ref == 'U1' else
           ('dd9c358ec88bb3db02b6', '680104155a9885161e43'))
    values = {}
    for name in names:
        dx, dy, signature = REGISTERS[name]
        left, y = x+dx, top+dy
        label(frame, (left+5, y-2, left+42, y+9), signature)
        values[name.lower()] = number(frame, left+43, y, 8)
    return values


SRAM = 0x20000000
VISIBLE_BYTES = 24*26


def memory(frame, windows, ref, dual, address, count, *, rects=None):
    title = 'RAM at 0x20000000 - '+ref
    rect = (rects if rects is not None else default_rects(dual))[title]
    pane(windows, title, rect)
    x, top = rect[:2]
    _title(frame, (x+15,top+8,x+183,top+27), ('5d5a17e5c63f2c24e8c0', '76c2e12acd23a5e9914b', 'bdb1566d6d78b5be4657')
           if ref == 'U1' else ('524b616ff9110de6f843', 'ccbe1d974f2d28435095'))
    data = bytearray()
    for offset in range(address-SRAM, address-SRAM+count):
        row, col = divmod(offset, 24)
        y = top+39+row*11
        if not data or col == 0:
            actual = number(frame, x+14, y, 8, font=_RAM)
            if actual != SRAM+row*24:
                raise EvidenceMissing(f'{ref} RAM 窗口行首地址已变化 0x{actual:08x}')
        data.append(number(frame, x+86+col*21, y, 2, font=_RAM))
    return bytes(data)


def source_row(frame, windows, bp, marker, *, rects=None):
    """Check the fixed source viewport before a gutter click and on replay."""
    ref = bp.get('node', 'U1')
    rect = (rects if rects is not None else default_rects(False))['Source Code - '+ref]
    hwnd = pane(windows, 'Source Code - '+ref, rect)
    x, top = rect[:2]
    _title(frame, (x+16,top+8,x+147,top+25), ('d46969841b06205073ec', '3e7eba5d273b2d3984e3')
           if ref == 'U1' else ('c5a90e8849691165b148', '9e6bdf1d8cd81eef0540'))
    label(frame, (x+22,top+48,x+685,top+62), bp['fileLabelSha256'])
    y = top + 53 + 15*bp['line']
    if marker == 'arrow':
        # The black execution arrow overlays the enabled red dot on a hit.
        label(frame, (x+16,y,x+35,y+13), '3ccabcd83bd2ddd0209a')
        label(frame, (x+816,y,x+830,y+13), '70d2439860478f0a3239')
    else:
        label(frame, (x+46,y,x+830,y+13), bp['rowSha256'])
        label(frame, (x+16,y,x+35,y+13), 'eb8cb7b7a13d896fd52a' if marker else '2cef858e3ab75e364b1e')
    return hwnd, (x+25, y+7)


def source_text(frame, line, *, rects=None, ref='U1'):
    # Yellow highlighting affects only the blue channel of this viewport.
    x, top = (rects if rects is not None else default_rects(False))['Source Code - '+ref][:2]
    y = top + 53 + 15*line
    row = frame.crop((x+46,y,x+830,y+13))
    return sha(row.getchannel('R').tobytes() + row.getchannel('G').tobytes())
