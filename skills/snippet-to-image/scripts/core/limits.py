"""Input constraints and budgets shared by requests, file readers and renderers."""
import re
from math import ceil, isfinite


MAX_PIXELS = 64_000_000
MAX_GUI_SIDE = 16_384
# Per source, manifest or compressed image, before decoding or copying into a data URL.
MAX_INPUT_BYTES = 64 * 1024 * 1024
# PNG pHYs stores unsigned 32-bit pixels per metre. One inch is 127/5000 metres.
MAX_DPI = (2**32 - 1) * 127 // 5000
MAX_TAB_SIZE = 1024  # A single stop can materialize this many spaces or terminal cells.
MAX_FONT_SIZE = 2000


def valid_path_string(value):
    """Reject malformed JSON paths before expansion without trimming real filenames."""
    return isinstance(value, str) and bool(value) and not re.search(r'[\x00\ud800-\udfff]', value)


def check_canvas(width, height, *, gui=False):
    """Check physical dimensions, including the last partial pixel on each axis."""
    limit = MAX_GUI_SIDE if gui else MAX_PIXELS
    if (any(type(side) not in (int, float) or not 0 < side <= limit for side in (width, height))
            or ceil(width) * ceil(height) > MAX_PIXELS):
        side_limit = f', {MAX_GUI_SIDE} per side' if gui else ''
        raise ValueError(f'image too large (max {MAX_PIXELS} pixels{side_limit}). Reduce --scale or paginate')


def scaled_font_size(size, scale):
    try:
        pixels = max(1, round(size * scale))
    except OverflowError:
        pixels = MAX_FONT_SIZE + 1
    if pixels > MAX_FONT_SIZE:
        raise ValueError(f'--font-size after --scale must be at most {MAX_FONT_SIZE} pixels')
    return pixels


def validate_numbers(req):
    if req.line_gap is not None and req.line_gap < 0:
        raise ValueError('--line-gap must be nonnegative')
    if req.max_columns is not None and req.max_columns < 2:
        raise ValueError('--max-columns must be at least 2')
    if req.split_lines is not None and req.split_lines <= 0:
        raise ValueError('--split-lines must be positive')
    for key in ('font_size', 'tab_size', 'scale', 'dpi'):
        value = getattr(req, key)
        if value is not None and (value <= 0 or (isinstance(value, float) and not isfinite(value))):
            raise ValueError(f"--{key.replace('_', '-')} must be positive and finite")
    if req.dpi > MAX_DPI:
        raise ValueError(f'--dpi must be at most {MAX_DPI} for PNG')
    if req.tab_size > MAX_TAB_SIZE:
        raise ValueError(f'--tab-size must be at most {MAX_TAB_SIZE}')
    # The plan resolves the exact preset size. Every positive integer size is at least 1.
    scaled_font_size(req.font_size or 1, req.scale)
    if req.line_gap and (req.line_gap > MAX_PIXELS or req.line_gap * req.scale > MAX_PIXELS):
        raise ValueError('image too large. Reduce --line-gap or --scale')


def read_bytes(path):
    """Reject oversized files up front and bound reads even if the file grows."""
    path = path.expanduser()
    size = path.stat().st_size
    if size <= MAX_INPUT_BYTES:
        with path.open('rb') as stream:
            data = stream.read(size + 1)
            if len(data) > size:
                data += stream.read(MAX_INPUT_BYTES + 1 - len(data))
        if len(data) <= MAX_INPUT_BYTES:
            return data
    raise ValueError(f'input too large (max {MAX_INPUT_BYTES} bytes): {path}')
