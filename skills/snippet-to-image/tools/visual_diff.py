#!/usr/bin/env python3
"""Compare two PNGs. The optional mask contains no source pixels or metadata."""
import argparse
import hashlib
import io
import json
import struct
from functools import reduce
from pathlib import Path

from PIL import Image, ImageChops

BLOCK = 12


def read_png(path):
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return {'error': 'missing'}, None, None
    except OSError:
        return {'error': 'unreadable'}, None, None
    try:
        # Pillow's verify stops at the IEND header. Check the final CRC as well.
        if not raw.endswith(b'\0\0\0\0IEND\xaeB`\x82'):
            raise ValueError('incomplete PNG')
        with Image.open(io.BytesIO(raw), formats=['PNG']) as im:
            im.verify()
        with Image.open(io.BytesIO(raw), formats=['PNG']) as im:
            if im.n_frames != 1:
                raise ValueError('expected a static image')
            pixels = im.convert('RGBA')
            return {'size': im.size, 'dpi': im.info.get('dpi')}, raw, pixels
    except (OSError, SyntaxError, ValueError, EOFError, IndexError, struct.error, Image.DecompressionBombError):
        return {'error': 'invalid_png'}, raw, None


def difference_mask(before, after):
    """Align top left. Count only the union of the two image footprints."""
    size = max(before.width, after.width), max(before.height, after.height)
    overlap = (0, 0, min(before.width, after.width), min(before.height, after.height))
    mask = Image.new('L', size)
    if before.size != after.size:
        mask.paste(1, (0, 0, *before.size))
        mask.paste(2, (0, 0, *after.size))
        before, after = before.crop(overlap), after.crop(overlap)
    # Include RGB changes even when both alpha values are identical or zero.
    delta = reduce(ImageChops.lighter, ImageChops.difference(before, after).split())
    mask.paste(delta.point([0] + [3] * 255), overlap)
    return mask


def save_mask(mask, output):
    # A pixel-for-pixel outline can reproduce text. Highlight entire 12px blocks instead.
    hits = mask.point(lambda v: 255 if v == 3 else 0).reduce(BLOCK)
    filled = hits.point(lambda v: 3 if v else 0).resize(
        (hits.width * BLOCK, hits.height * BLOCK), Image.Resampling.NEAREST)
    preview = filled.crop((0, 0, *mask.size))
    preview.paste(mask, mask=mask.point(lambda v: 255 if v in (1, 2) else 0))
    preview.putpalette([25, 33, 45, 255, 88, 92, 43, 211, 213, 255, 204, 59])
    output.parent.mkdir(parents=True, exist_ok=True)
    preview.save(output, format='PNG')


def fingerprint(path):
    info, raw, pixels = read_png(path)
    if 'error' in info:
        raise ValueError(f'{path}: {info["error"]}')
    return dict(**info, png=hashlib.sha256(raw).hexdigest(), rgba=hashlib.sha256(pixels.tobytes()).hexdigest())


def compare_fingerprint(reference, actual, *, strict_bytes=False, dpi=None):
    """Installed skills carry expected hashes, without the source screenshots."""
    new, raw, pixels = read_png(actual)
    issues = []
    byte_diff = pixel_diff = None
    if 'error' in new:
        issues.append(f"actual_{new['error']}")
    else:
        byte_diff = hashlib.sha256(raw).hexdigest() != reference['png']
        pixel_diff = (tuple(reference['size']) != pixels.size or
                      hashlib.sha256(pixels.tobytes()).hexdigest() != reference['rgba'])
        if dpi is not None and (not new['dpi'] or any(abs(v - dpi) >= .1 for v in new['dpi'])):
            issues.append('actual_dpi')
        if byte_diff and strict_bytes:
            issues.append('byte_diff')
        if pixel_diff:
            issues.append('pixel_diff')
    return dict(ok=not issues, issues=issues, baseline={key: reference[key] for key in ('size', 'dpi')},
                actual=new, byte_diff=byte_diff, pixel_diff=pixel_diff, changed_pixels=None, bbox=None)


def compare(baseline, actual, *, output=None, strict_bytes=False, dpi=None):
    old, left, before = read_png(baseline)
    new, right, after = read_png(actual)
    issues = []
    for side, info in (('baseline', old), ('actual', new)):
        if 'error' in info:
            issues.append(f"{side}_{info['error']}")
        elif dpi is not None and (not info['dpi'] or any(abs(v - dpi) >= .1 for v in info['dpi'])):
            issues.append(f'{side}_dpi')
    byte_diff = left != right if left is not None and right is not None else None
    if strict_bytes and byte_diff:
        issues.append('byte_diff')
    changed = bbox = None
    if before is not None and after is not None:
        changed = 0
        if byte_diff:
            mask = difference_mask(before, after)
            changed = mask.width * mask.height - mask.histogram()[0]
            bbox = mask.getbbox()
            if changed:
                issues.append('pixel_diff')
                if output is not None:
                    if output.exists() and (output.samefile(baseline) or output.samefile(actual)):
                        raise ValueError('mask would overwrite a source image')
                    save_mask(mask, output)
    return dict(ok=not issues, issues=issues, baseline=old, actual=new, byte_diff=byte_diff,
                pixel_diff=None if changed is None else bool(changed), changed_pixels=changed, bbox=bbox)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('actual', type=Path)
    parser.add_argument('--output', type=Path, help='Mask with yellow 12px change blocks, red removed, cyan added')
    parser.add_argument('--strict-bytes', action='store_true', help='Also fail on encoding-only differences')
    parser.add_argument('--dpi', type=int, help='Require both resolutions to be within 0.1 of this DPI')
    args = parser.parse_args(argv)
    try:
        result = compare(**vars(args))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result))
    return int(not result['ok'])


if __name__ == '__main__':
    raise SystemExit(main())
