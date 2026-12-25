"""Style database messages and compose two measured images."""
from PIL import Image, ImageDraw

from .content.messages import messages
from .parsers import Span


def message_lines(text, suffix, theme):
    dark = sum(theme.background) < sum(theme.foreground)
    colors = {'error': (255, 118, 118) if dark else (193, 28, 28),
              'success': (118, 202, 133) if dark else (0, 120, 52)}
    return [[Span(line, colors.get(status, theme.foreground))] for line, status in messages(text, suffix)]


def compose(query, result, theme, *, scale, grid, rule):
    gap = max(2, round(8 * scale))
    thickness = max(1, round(scale))
    width = max(query.width, result.width)
    y = query.height + gap
    offset = y if grid else y + thickness + gap
    height = offset + result.height
    if width * height > 64_000_000:
        raise ValueError('query and result exceed 64 million pixels; reduce --scale or paginate')
    image = Image.new('RGB', (width, height), theme.background)
    image.paste(query, (0, 0))
    if not grid:
        ImageDraw.Draw(image).rectangle((0, y, width - 1, y + thickness - 1), fill=rule)
    image.paste(result, (0, offset))
    return image
