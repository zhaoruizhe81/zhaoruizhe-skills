#!/usr/bin/env python3
"""生成底部导航、购物车、星级、对勾及遮罩 PNG。"""
import argparse
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent / 'assets'
S = 4  # supersample


def canvas():
    return Image.new('RGBA', (24 * S, 24 * S), (0, 0, 0, 0))


def home(color):
    im = canvas(); d = ImageDraw.Draw(im)
    d.polygon([(3 * S, 11 * S), (12 * S, 3 * S), (21 * S, 11 * S),
               (18.5 * S, 11 * S), (12 * S, 5.6 * S), (5.5 * S, 11 * S)], fill=color)
    d.rounded_rectangle([5.5 * S, 10 * S, 18.5 * S, 21 * S], radius=2 * S, fill=color)
    d.rounded_rectangle([10 * S, 15 * S, 14 * S, 21 * S], radius=1 * S, fill=(0, 0, 0, 0))
    return im


def crown(color):
    im = canvas(); d = ImageDraw.Draw(im)
    d.polygon([(3 * S, 19 * S), (4.5 * S, 7 * S), (9 * S, 12.5 * S),
               (12 * S, 5 * S), (15 * S, 12.5 * S), (19.5 * S, 7 * S),
               (21 * S, 19 * S)], fill=color)
    d.rounded_rectangle([4 * S, 19 * S, 20 * S, 21 * S], radius=1 * S, fill=color)
    return im


def receipt(color):
    im = canvas(); d = ImageDraw.Draw(im)
    d.rounded_rectangle([5 * S, 3 * S, 19 * S, 21 * S], radius=2.2 * S, fill=color)
    for y in (8, 12, 16):
        d.rounded_rectangle([8 * S, y * S, 16 * S, (y + 1.2) * S], radius=0.6 * S,
                            fill=(0, 0, 0, 0))
    return im


def person(color):
    im = canvas(); d = ImageDraw.Draw(im)
    d.ellipse([8 * S, 3.5 * S, 16 * S, 11.5 * S], fill=color)
    d.pieslice([4 * S, 12 * S, 20 * S, 28 * S], 180, 360, fill=color)
    return im


def cart(color):
    im = canvas(); d = ImageDraw.Draw(im)
    d.line([(2 * S, 4 * S), (5.2 * S, 4 * S), (7 * S, 8 * S)],
           fill=color, width=int(1.6 * S), joint='curve')
    d.polygon([(6.6 * S, 8 * S), (21 * S, 8 * S), (18.6 * S, 15.4 * S),
               (7.6 * S, 15.4 * S)], outline=color)
    d.line([(6.6 * S, 8 * S), (7.6 * S, 15.4 * S), (18.6 * S, 15.4 * S),
            (21 * S, 8 * S)], fill=color, width=int(1.7 * S), joint='curve')
    for cx in (9.4, 17):
        d.ellipse([(cx - 1.5) * S, 17.4 * S, (cx + 1.5) * S, 20.4 * S], fill=color)
    return im


def check(color):
    im = canvas(); d = ImageDraw.Draw(im)
    d.line([(4 * S, 12.4 * S), (9.6 * S, 18 * S), (20 * S, 6.4 * S)],
           fill=color, width=int(3.2 * S), joint='curve')
    return im


def star(color):
    """五角星：外接圆 r=9.6，内圆 r=4.1，10 点交替。"""
    import math
    im = canvas(); d = ImageDraw.Draw(im)
    cx = cy = 12 * S
    R, r = 9.6 * S, 4.1 * S
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rad = R if i % 2 == 0 else r
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    d.polygon(pts, fill=color)
    return im


YELLOW = (255, 176, 0, 255)
GRAY = (186, 191, 199, 255)
DARK = (61, 62, 66, 255)
WHITE = (255, 255, 255, 255)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, nargs='?', default=OUT, help='输出目录（默认 scripts/assets）')
    out = parser.parse_args().output
    icons = {'ic_star_on': star(YELLOW), 'ic_star_off': star(GRAY),
             'ic_cart': cart(DARK), 'ic_check': check(WHITE)}
    for key, fn in [('home', home), ('member', crown), ('orders', receipt), ('profile', person)]:
        icons['tab_' + key] = fn(GRAY)
        icons['tab_' + key + '_on'] = fn(YELLOW)

    images = {out / f'{key}.png': im.resize((48, 48), Image.LANCZOS) for key, im in icons.items()}
    images[out / 'dim.png'] = Image.new('RGBA', (8, 8), (0, 0, 0, 84))
    out.mkdir(parents=True, exist_ok=True)
    for path in images:
        if path.exists() or path.is_symlink():
            parser.error(f'文件已存在，请指定新的输出目录：{path}')
    for path, im in images.items():
        with path.open('xb') as stream:
            im.save(stream, format='PNG')
    print('icons written to', out)


if __name__ == '__main__':
    main()
