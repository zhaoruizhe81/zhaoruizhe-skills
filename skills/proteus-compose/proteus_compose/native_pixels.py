"""Decode the Proteus 8.17 running clock and terminal from captured pixels."""
from .evidence_io import EvidenceMissing


# Measured 100% DPI ANIMATING glyphs. Refuse a different theme/font rather
# than interpolating missing digits or substituting elapsed desktop time.
_PREFIX = (0x108498c23fa423c0, 0x38c498c704262420, 0x28c498c504262800,
           0x28a4954504252804, 0x44a49548842528e0, 0x7c94954f8424a820,
           0x449c96488424e820, 0xc68c9258c4246460, 0x828c9050442463e4)
_DIGITS = (0x1e492cf3cd249e, 0x4704104104104, 0x1e48308631843f,
           0x1c48208e083c9e, 0x618e396dbf186, 0x1e4107920c3c9e,
           0xe490c3ec9348e, 0x3f04208410c208, 0xe49248c4b349e, 0x1c4b24df0c249c)


# Proteus 8.17 Virtual Terminal, Windows 100% DPI, 6 x 12 cells.
_FONT = dict(zip((
    0x10428a2917d1440000, 0x791451791451780000, 0x391450410451380000, 0x712451451452700000,
    0x7d04107904107c0000, 0x7d0410790410400000, 0x391450413453340000, 0x4514517d1451440000,
    0x384104104104380000, 0x82082082492300000, 0x492514614512480000, 0x4104104104107c0000,
    0x4516db6d5555540000, 0x4596555554d3440000, 0x391451451451380000, 0x791451790410400000,
    0x391451451552340000, 0x791451792451440000, 0x391448102451380000, 0x7c4104104104100000,
    0x451451451451380000, 0x45144a28a104100000, 0x55555554a28a280000, 0x45128a10a291440000,
    0x45128a104104100000, 0x7c10821082107c0000, 0x312492492492300000, 0x10c104104104100000,
    0x312482108210780000, 0x312482302492300000, 0x8618a2927c2080000, 0x79041c482492300000,
    0x312490712492300000, 0x782084104208200000, 0x312492312492300000, 0x312492382492300000,
    0x78001e000000000, 0xc300000, 0x3f000, 0x41047c4104000000, 0x780000000000, 0,
), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789=._+- ', strict=True))


def terminal_text(image):
    if image.size != (450, 250):
        raise EvidenceMissing('终端需要默认尺寸 450×250 和 100% 缩放')
    pixels = image.convert('RGB').load()
    lines = []
    for top in range(37, 229, 12):
        row = []
        for left in range(12, 420, 6):
            bits = 0
            for y in range(top, top+12):
                for x in range(left, left+6):
                    r,g,b = pixels[x,y]
                    bits = bits*2 + (g > 140 and r < 64 and b < 64)
            row.append(_FONT.get(bits, '?'))
        lines.append(''.join(row).rstrip())
    return '\n'.join(lines).rstrip()


def clock_us(image):
    """Decode a raw status bar, a complete screenshot or a historical screen crop."""
    region = image.crop((0, max(0, image.height - 32), min(820, image.width), image.height))
    width = region.width
    bits = region.convert('L').point(lambda v: int(v < 156)).tobytes()
    prefix = bytes(int(i) for i in f'{_PREFIX[0]:064b}')
    pos = bits.find(prefix)
    while pos >= 0:
        if pos % width + 147 <= width and all(
                bits[pos+i*width:pos+i*width+64] == bytes(int(b) for b in f'{row:064b}')
                for i, row in enumerate(_PREFIX)):
            break
        pos = bits.find(prefix, pos+1)
    if pos < 0:
        raise EvidenceMissing('未识别运行状态 ANIMATING，请核对窗口、字体和 DPI')

    def glyph(x, n=6):
        value = 0
        for i in range(9):
            start = pos + 66 + x + i*width
            for b in bits[start:start+n]:
                value = value*2 + b
        return value

    def digit(x):
        value = glyph(x)
        # ClearType blends the last pixel of zero with an adjacent four.
        return 0 if value == 0x1e492cf3cd349e else _DIGITS.index(value)

    def number(x, n):
        try:
            return int(''.join(str(digit(x+6*i)) for i in range(n)))
        except ValueError:
            raise EvidenceMissing('时间数字不完整或字体不匹配') from None

    if glyph(6, 3) == 2 and number(0, 1) == 0:
        return number(9, 9) // 1000
    if (glyph(12, 3), glyph(27, 3), glyph(42, 3)) != (0x10002, 0x10002, 2):
        raise EvidenceMissing('仿真时间格式不支持')
    h, m, s = (number(i, 2) for i in (0, 15, 30))
    if m >= 60 or s >= 60:
        raise EvidenceMissing('无效时间')
    return ((h*60+m)*60+s)*1000000 + number(45, 6)
