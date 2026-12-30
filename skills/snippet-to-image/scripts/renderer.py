"""Shared cell layout and PNG rendering for all input formats."""
from functools import lru_cache
from math import ceil

from PIL import Image, ImageChops, ImageDraw
from wcwidth import iter_graphemes, wcswidth

from .core.limits import GLYPH_CACHE_PIXELS, check_canvas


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


def raster_glyph(fonts, glyph, width, bold=False, italic=False):
    face = fonts.for_cluster(glyph)
    color = fonts.is_color(face)
    size = fonts.primary.size
    stroke = max(1, round(size / 32)) if bold and not color else 0
    x0, y0, x1, y1 = face.getbbox(glyph, anchor='ls', stroke_width=stroke)
    bounds = max(1, x1 - x0), max(1, y1 - y0)
    check_canvas(*bounds)
    bitmap = Image.new('RGBA' if color else 'L', bounds)
    ImageDraw.Draw(bitmap).text((-x0, -y0), glyph, font=face, anchor='ls',
                                fill='white', stroke_width=stroke, embedded_color=color)
    if color:
        # Fit a fixed bitmap strike (or an unshaped sequence) to its cells.
        ratio = min(width / bitmap.width, size / bitmap.height)
        target = max(1, round(bitmap.width * ratio)), max(1, round(bitmap.height * ratio))
        check_canvas(*target)
        bitmap = bitmap.resize(target, Image.Resampling.LANCZOS)
        return bitmap, round((width - bitmap.width) / 2), -round(bitmap.height * .85)
    advance = face.getlength(glyph)
    # Without shaping support, a joined sequence can become several separate
    # glyphs. Keep those inside the cluster rather than covering the next cell.
    if len(glyph) > 1 and advance > width * 1.5:
        target = max(1, round(width)), bitmap.height
        check_canvas(*target)
        bitmap = bitmap.resize(target, Image.Resampling.LANCZOS)
        offset = 0
    else:
        offset = x0 + round((width - advance) / 2)
    if italic:
        shift = ceil(bitmap.height * .22)
        check_canvas(bitmap.width + shift, bitmap.height)
        bitmap = bitmap.transform((bitmap.width + shift, bitmap.height), Image.Transform.AFFINE,
                                  (1, .22, -shift, 0, 1, 0), Image.Resampling.BICUBIC)
        offset -= round(y1 * .22)
    return bitmap, offset, y0


def paste_glyph(image, ink, x, baseline, color):
    bitmap, dx, dy = ink
    pos = x + dx, baseline + dy
    if bitmap.mode == 'L':
        image.paste(color, (*pos, pos[0] + bitmap.width, pos[1] + bitmap.height), bitmap)
    else:
        image.paste(bitmap, pos, bitmap)


def draw_canvas(lines, fonts, theme, *, tab_size=4, line_numbers=False, scale=1,
                line_gap=4, start_line=1, number_digits=None):
    primary = fonts.primary
    cell = max(1, primary.getlength('0'))
    ascent, descent = primary.getmetrics()
    digits = max(number_digits or 0, len(str(start_line + len(lines) - 1)))
    gutter = round(digits * cell + 16 * scale) if line_numbers else 0
    pad, gap = primary.size, round(line_gap * scale)
    # Reject impossible page heights before rasterizing any fallback glyphs.
    check_canvas(2 * pad + gutter, 2 * pad + len(lines) * (ascent + descent + gap))

    thickness = max(1, round(primary.size / 16))

    @lru_cache(maxsize=max(1, min(4096, GLYPH_CACHE_PIXELS // primary.size ** 2)))
    def raster(glyph, width, bold, italic):
        return raster_glyph(fonts, glyph, width * cell, bold, italic)

    def layout(line):
        for col, width, glyph, span in _styled_cells(line, tab_size):
            if glyph == ' ' and span.bg is None and not (span.underline or span.strike):
                continue
            x = gutter + round(col * cell)
            end = gutter + round((col + width) * cell)
            ink = None if glyph == ' ' else raster(glyph, width, span.bold, span.italic)
            yield x, end, span, ink

    # Measure actual ink including fallback faces and negative bearings before drawing.
    left = right = 0
    for line in lines:
        for x, end, span, ink in layout(line):
            if span.bg is not None or span.underline or span.strike:
                right = max(right, end)
            if span.underline:
                descent = max(descent, 2 * thickness)
            if ink:
                bitmap, dx, dy = ink
                left = min(left, x + dx)
                right = max(right, x + dx + bitmap.width)
                ascent = max(ascent, -dy)
                descent = max(descent, dy + bitmap.height)

    height = ascent + descent + gap
    offset = pad - left
    size = offset + max(gutter, right) + pad, 2 * pad + len(lines) * height
    check_canvas(*size)
    image = Image.new('RGB', size, theme.background)
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        top = pad + i * height
        baseline = top + ascent
        if line_numbers:
            draw.text((offset, baseline), str(i + start_line).rjust(digits),
                      fill=theme.line_number, font=primary, anchor='ls')
        # Paint every background first so a following cell can't erase overhangs.
        if any(span.bg is not None for span in line):
            for x, end, span, _ in layout(line):
                if span.bg is not None:
                    draw.rectangle((offset + x, top, offset + end - 1, top + height - 1), span.bg)
        for x, end, span, ink in layout(line):
            if ink:
                paste_glyph(image, ink, offset + x, baseline, span.fg)
            if span.underline:
                y = baseline + thickness
                draw.rectangle((offset + x, y, offset + end - 1, y + thickness - 1), span.fg)
            if span.strike:
                y = baseline - round(primary.size * .3)
                draw.rectangle((offset + x, y, offset + end - 1, y + thickness - 1), span.fg)
    return image


def text_image(lines, fonts, theme, **layout):
    with draw_canvas(lines, fonts, theme, **layout) as canvas:
        return crop_to_content(canvas, theme.background)
