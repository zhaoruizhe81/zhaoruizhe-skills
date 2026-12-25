"""Measure Proteus 8.17 channel A from paired, calibrated desktop captures."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from PIL import Image


# The right-hand timebase readout is part of the evidence. Never infer it
# from a filename or from the project's initial scope configuration.
SCALES = {
    'b9d96a18351229f815cf0a29cce5f505760134a73736099ab2a74a05f42805db': 1000,
    '24630491ce32cac23193f6a55750181ed9438ba03e036d7c2ad59f46a5e0f9d7': 5000,
}


def pulses(path, scale_us):
    with Image.open(path) as image:
        if image.format != 'PNG' or image.size != (1384, 877):
            raise ValueError('需要 100% 缩放的 1384×877 示波器 PNG')
        rgb = image.convert('RGB')
    readout = rgb.crop((888, 845, 925, 859)).tobytes()
    if SCALES.get(sha256(readout).hexdigest()) != scale_us:
        raise ValueError(f'未确认 {scale_us} µs/格')
    px = rgb.load()
    if any(px[x, 151] != (0, 64, 0) for x in range(9, 810, 40)):
        raise ValueError('横向网格不符合标定')
    # Measure the high plateaus, checking both edge crossings and the return
    # to baseline. This layout uses the yellow 3.3 V signal at 5 V/div.
    def yellow(x, y):
        return px[x, y] == (255, 245, 0)

    row = range(12, 807)
    highs = [x for x in row if yellow(x, 288) or yellow(x, 289)]
    spans = []
    for x in highs:
        if not spans or x != spans[-1][1]:
            spans.append([x, x+1])
        else:
            spans[-1][1] += 1
    edges = [x for x in row if yellow(x, 301)]
    if not spans or len(edges) != len(spans)*2 or any(
            abs(edge-x) > 1 for edge, x in zip(edges, (x for span in spans for x in span))):
        raise ValueError('缺少完整的 A 通道脉冲')
    if any(not (yellow(x, 314) or yellow(x, 315)) for x in row
           if not any(a-2 <= x <= b+2 for a, b in spans)):
        raise ValueError('低电平轨迹缺失')
    return spans


def measure(wide, zoom):
    coarse, fine = pulses(wide, 5000), pulses(zoom, 1000)
    if len(coarse) < 4 or len(fine) != 1:
        raise ValueError('宽图需至少三个完整周期，细图需一个完整高脉冲')
    periods = [b[0]-a[0] for a, b in zip(coarse, coarse[1:])]
    period = median(periods)*125
    width = (fine[0][1]-fine[0][0])*25
    if max(periods)-min(periods) > 2 or any(abs((b-a)*125-width) > 250 for a,b in coarse):
        raise ValueError('周期不稳定或两档测量的脉宽不一致')
    return dict(periodUs=period, highUs=width, frequencyHz=1e6/period,
                dutyPercent=100*width/period, usPerPixel=dict(wide=125, zoom=25),
                spansPx=dict(wide=coarse, zoom=fine),
                sha256={k:sha256(p.read_bytes()).hexdigest() for k,p in [('wide',wide),('zoom',zoom)]})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wide', type=Path, help='5 ms/div PNG')
    parser.add_argument('zoom', type=Path, help='1 ms/div PNG')
    args = parser.parse_args()
    try:
        print(json.dumps(measure(args.wide, args.zoom), indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(3, f'untested: {exc}\n')
