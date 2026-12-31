"""Terminal cells, browser text blocks and bounded post-capture cropping."""
from math import ceil
from unicodedata import bidirectional

from PIL import Image, ImageChops
from wcwidth import iter_graphemes, wcswidth

from .core import limits


def crop_to_content(image, background):
    # Keep scratch space bounded even when a log is thousands of rows tall.
    step = max(1, 512_000 // image.width)
    left, top, right, bottom = image.width, image.height, 0, 0
    for y in range(0, image.height, step):
        band = image.crop((0, y, image.width, min(y + step, image.height)))
        blank = Image.new(image.mode, band.size, background)
        box = ImageChops.difference(band, blank).getbbox()
        if box:
            left, top = min(left, box[0]), min(top, y + box[1])
            right, bottom = max(right, box[2]), y + box[3]
    return image.crop((left, top, right, bottom) if right else (0, 0, 1, 1))


def cells(line, tab_size):
    for column, width, glyph, span in _styled_cells(line, tab_size):
        yield column, width, glyph, span.fg, span.bg


def _styled_cells(line, tab_size):
    # Style boundaries may fall inside a grapheme. Its first code point owns it.
    text = ''.join(span.text for span in line)
    spans = iter(line)
    position = end = 0
    column = 0
    for glyph in text if text.isascii() else iter_graphemes(text):
        while position >= end:
            span = next(spans)
            end += len(span.text)
        position += len(glyph)
        if glyph == '\t':
            width = tab_size - column % tab_size
            glyph = ' '
        else:
            width = 1 if ' ' <= glyph <= '~' and len(glyph) == 1 else wcswidth(glyph)
            if width <= 0:
                continue
        yield column, width, glyph, span
        column += width


def _runs(line, tab_size):
    """Pack uniform cells and keep adjacent right-to-left letters together for shaping."""
    if all(span.text.isascii() and span.text.isprintable() for span in line):
        column = 0
        for span in line:
            end = column + len(span.text)
            yield column, end, span.text, span
            column = end
        return

    chunk = []
    previous = owner = None
    start = end = 0
    for column, width, glyph, span in _styled_cells(line, tab_size):
        if width == 1 and glyph.isascii():
            group = 'ascii'
        elif width == 2 and len(glyph) == 1 and glyph.isalpha() and ord(glyph) <= 0xffff:
            group = 'wide'
        elif bidirectional(glyph[0]) in ('R', 'AL'):
            group = 'rtl'
        else:
            group = None
        if chunk and (group != previous or span is not owner or len(chunk) == 2048):
            yield start, column, ''.join(chunk), owner
            chunk.clear()
        end = column + width
        if group:
            if not chunk:
                start, owner, previous = column, span, group
            chunk.append(glyph)
        else:
            yield column, end, glyph, span
    if chunk:
        yield start, end, ''.join(chunk), owner


def _hex(rgb):
    return '#' + bytes(rgb).hex()


def _check_width(width, height):
    limits.check_canvas(width, height)
    # The host tiles vertically. Even one row must fit a Chromium canvas.
    if width > 32_767:
        raise ValueError('image too wide. Reduce --scale or wrap with --max-columns')


def text_block(lines, fonts, theme, *, tab_size=4, line_numbers=False, scale=1,
               line_gap=4, start_line=1, number_digits=None):
    """Describe one physical-pixel canvas. Each row can be rendered independently."""
    primary = fonts.primary
    pad = primary.size
    cell = max(1, primary.getlength('0'))
    ascent, descent = primary.getmetrics()
    thickness = max(1, round(pad / 16))
    line_height = ceil(ascent) + max(ceil(descent), 2 * thickness) + round(line_gap * scale)
    digits = max(number_digits or 0, len(str(start_line + len(lines) - 1)))
    gutter = round(digits * cell + 16 * scale) if line_numbers else 0
    height = 2 * pad + len(lines) * line_height
    width = 2 * pad + gutter
    _check_width(width, height)
    if lines and 2 * pad + line_height > 32_767:
        raise ValueError('line too tall. Reduce --line-gap or --scale')

    styles, style_ids, rows = [], {}, []
    for number, line in enumerate(lines, start_line):
        runs = []
        for column, end, text, span in _runs(line, tab_size):
            # Undecorated blanks only affect the position of subsequent text.
            if span.bg is None and not (span.underline or span.strike):
                text = text.rstrip(' ')
                if not text:
                    continue
                if text.isascii():
                    end = column + len(text)
            right = 2 * pad + gutter + ceil(end * cell)
            if right > width:
                width = right
                _check_width(width, height)
            key = span.fg, span.bg, span.bold, span.italic, span.underline, span.strike
            if key not in style_ids:
                style_ids[key] = len(styles)
                styles.append(dict(fg=_hex(span.fg), bg=_hex(span.bg) if span.bg else None,
                                   bold=span.bold, italic=span.italic,
                                   underline=span.underline, strike=span.strike))
            runs.append([column, end, style_ids[key], text])
        rows.append(dict(number=str(number).rjust(digits) if line_numbers else '', runs=runs))

    return dict(kind='text', background=_hex(theme.background), width=width, height=height,
                font=primary.getname()[0], fontSize=pad, cellWidth=cell, lineHeight=line_height,
                padding=pad, ascent=ceil(ascent), thickness=thickness, gutter=gutter,
                lineColor=_hex(theme.line_number), rows=rows, styles=styles,
                maxPixels=limits.MAX_PIXELS)
