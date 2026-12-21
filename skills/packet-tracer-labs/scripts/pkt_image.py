"""Read Packet Tracer port indicators. Public image coordinates refer to the full shot."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
import re


# Maximized 1920x1080 PT: exclude toolbars, the device palette and the taskbar.
DEFAULT_BOX = (0, 160, 1895, 850)
OPEN_KERNEL = 5  # wider than a typical 3px serial cable
MIN_TRIANGLE_AREA = 4  # pixels remaining after erosion
MAX_TRIANGLE_AREA = 256
MAX_TRIANGLE_SIDE = 24
COLOURS = ("green", "red", "orange")
_RUN = re.compile(rb"[^\x00]+")
_PNG_IEND = bytes.fromhex("00000000 49454e44 ae426082")  # zero length, IEND, CRC


def _thr(img, op: str, n: int):
    test = {"gt": lambda v: v > n, "lt": lambda v: v < n}[op]
    return img.point(lambda v: 255 if test(v) else 0)


def _subtract(a, b):
    from PIL import ImageChops
    return ImageChops.subtract(a, b)


def _sub_gt(a, b, n: int):
    return _thr(_subtract(a, b), "gt", n)


def _and(*masks):
    from PIL import ImageChops
    out = masks[0]
    for mask in masks[1:]:
        out = ImageChops.darker(out, mask)
    return out


def colour_masks(img):
    """Return disjoint green, red and orange masks for a cropped RGB image."""
    from PIL import ImageOps
    r, g, b = img.split()
    green = _and(_sub_gt(g, r, 60), _sub_gt(g, b, 60), _thr(g, "gt", 120))
    orange = _and(_thr(r, "gt", 200), _thr(g, "gt", 110),
                  _thr(g, "lt", 190), _thr(b, "lt", 90))
    # Amber dots can also satisfy the red channel-distance test.
    red = _and(_sub_gt(r, g, 90), _sub_gt(r, b, 90), _thr(r, "gt", 150),
               ImageOps.invert(orange))
    return green, red, orange


def _open_mask(mask):
    """Erode thin cable strokes before finding connected components."""
    from PIL import ImageFilter
    return mask.filter(ImageFilter.MinFilter(OPEN_KERNEL))


def blobs(mask, min_area: int = MIN_TRIANGLE_AREA) -> list[dict]:
    """Eight-connected components in mask coordinates, with half-open bounds."""
    box = mask.getbbox()
    if not box:
        return []
    sub = mask.crop(box)
    w, h = sub.size
    pixels = sub.tobytes()
    # Flood-fill whole horizontal runs. A solid background needs one run per
    # row instead of a Python set and several lists of every coloured pixel.
    rows = [bytearray(pixels[i:i + w]) for i in range(0, len(pixels), w)]
    out = []
    for y, row in enumerate(rows):
        for seed in _RUN.finditer(row):
            stack = [(y, seed.start())]
            left, top, right, bottom, area = w, y, 0, y, 0
            while stack:
                cy, cx = stack.pop()
                line = rows[cy]
                if not line[cx]:
                    continue
                x0 = line.rfind(0, 0, cx) + 1
                x1 = line.find(0, cx)
                if x1 == -1:
                    x1 = w
                line[x0:x1] = bytes(x1 - x0)
                area += x1 - x0
                left, right = min(left, x0), max(right, x1)
                bottom = max(bottom, cy)
                for adj in (cy - 1, cy + 1):
                    if 0 <= adj < h:
                        # Extend by one pixel on both ends for diagonal contact.
                        runs = _RUN.finditer(rows[adj], max(0, x0 - 1), x1 + 1)
                        stack.extend((adj, m.start()) for m in runs)
            if area >= min_area:
                out.append({"area": area, "bbox": (left + box[0], top + box[1],
                                                  right + box[0], bottom + 1 + box[1])})
    return out


def _indicators(mask, ox, oy):
    for part in blobs(_open_mask(mask)):
        x0, y0, x1, y1 = part["bbox"]
        width, height = x1 - x0, y1 - y0
        # Reject solid panels, thick cable remnants and sparse diagonal runs.
        if (part["area"] > MAX_TRIANGLE_AREA or max(width, height) > MAX_TRIANGLE_SIDE
                or max(width, height) > 4 * min(width, height)
                or 4 * part["area"] < width * height):
            continue
        part["bbox"] = (x0 + ox, y0 + oy, x1 + ox, y1 + oy)
        yield part


def _canvas(size, box):
    w, h = size
    if box is None:
        return DEFAULT_BOX if w >= DEFAULT_BOX[2] and h >= DEFAULT_BOX[3] else (0, 0, w, h)
    try:
        if isinstance(box, str):
            box = tuple(map(int, box.split(",")))
        x0, y0, x1, y1 = box
        if not all(isinstance(v, int) for v in (x0, y0, x1, y1)):
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("--box must be four integers x0,y0,x1,y1") from None
    if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
        raise ValueError(f"--box {box} must be nonempty and inside the {w}x{h} image")
    return x0, y0, x1, y1


@contextmanager
def _decoded_image(path):
    """Verify and then decode one shot, keeping the same file open for both steps."""
    from PIL import Image
    with (nullcontext(path) if hasattr(path, "read") else open(path, "rb")) as stream:
        with Image.open(stream) as probe:
            probe.verify()
            if probe.format == "PNG":
                # Pillow stops at the IEND header without checking its trailing CRC.
                stream.seek(-len(_PNG_IEND), 2)
                if stream.read(len(_PNG_IEND)) != _PNG_IEND:
                    raise OSError("incomplete or invalid PNG IEND chunk")
        stream.seek(0)
        with Image.open(stream) as source:
            source.load()
            yield source


def decoded_size(path):
    """Decode even non-topology screenshots, including their pixel data."""
    with _decoded_image(path) as source:
        return source.size


def analyse_image(path, box=None, debug=None) -> dict:
    from PIL import ImageDraw
    with _decoded_image(path) as source:
        box = _canvas(source.size, box)
        im = source.convert("RGB")
    masks = colour_masks(im.crop(box))
    res = {"path": str(path), "size": im.size, "box": list(box),
           "red_pixels": masks[1].histogram()[255]}
    for key, mask in zip(COLOURS, masks):
        res[key] = list(_indicators(mask, box[0], box[1]))
    if debug:
        draw = ImageDraw.Draw(im)
        draw.rectangle((box[0], box[1], box[2] - 1, box[3] - 1), outline="blue", width=2)
        for key in COLOURS:
            for part in res[key]:
                x0, y0, x1, y1 = part["bbox"]
                draw.rectangle((x0 - 3, y0 - 3, x1 + 2, y1 + 2), outline=key, width=2)
        im.save(debug)
        res["debug"] = str(debug)
    return res


def judge(res: dict, min_triangles: int = 1) -> tuple[str, str]:
    """Judge one canvas. Callers decide whether an empty canvas is required."""
    g, r, o = (len(res[key]) for key in COLOURS)
    total = g + r + o
    if r:
        where = ", ".join(f"({(x0 + x1) // 2},{(y0 + y1) // 2})"
                          for x0, y0, x1, y1 in (part["bbox"] for part in res["red"]))
        return "FAIL", f"{r} red triangle(s) = link down at {where}"
    if not total:
        return "NONE", "no status triangles in the canvas region (check the shot or --box)"
    if total < min_triangles:
        return "FAIL", f"only {total} triangle(s), --min-triangles is {min_triangles}"
    if o:
        return "WAIT", f"{o} orange triangle(s) = STP/negotiation in progress; re-shoot later"
    return "PASS", f"{g} green triangle(s), 0 red, 0 orange"
