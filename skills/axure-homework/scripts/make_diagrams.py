#!/usr/bin/env python3
# 原型说明文档配图生成：裁剪页面截图 + PIL 绘制业务流程图/功能架构图/线框流程图
# 用法: python3 make_diagrams.py <截图目录> <输出目录>
# 可提供 mall_{home,login,detail,cart,mine}.png，默认取 2940x1912 全屏中的手机区域。
import argparse
import math
import os
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

CROP = (816, 500, 1680, 1548)  # Axure 画布手机区域（物理像素，2x 逻辑）
FONTS = ('Hiragino Sans GB.ttc', 'PingFang.ttc', 'NotoSansCJK-Regular.ttc',
         'SourceHanSansSC-Regular.otf', 'msyh.ttc', 'simhei.ttf', 'wqy-zenhei.ttc')

def choose_font(path):
    for candidate in ([path] if path else FONTS):
        try:
            face = ImageFont.truetype(candidate, 20)
            return lru_cache(maxsize=None)(lambda size: face.font_variant(size=size))
        except OSError:
            continue
    raise ValueError(f'未找到可用中文字体，请用 --font 指定字体文件：{path or FONTS}')

INK = (40, 36, 33); BRAND = (138, 75, 47); SOFT = (247, 239, 230); LINE = (190, 170, 150)

def arrow(d, p1, p2):
    d.line([p1, p2], fill=BRAND, width=3)
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    for da in (2.6, -2.6):
        d.line([p2, (p2[0] + 14 * math.cos(ang + da), p2[1] + 14 * math.sin(ang + da))], fill=BRAND, width=3)

def save_diagrams(args):
    if not args.source.is_dir():
        raise ValueError(f'截图目录不存在：{args.source}')
    font = choose_font(args.font)
    images = {'flow': flow(font), 'arch': arch(font), 'wireflow': wireflow(font)}
    for name in ['home', 'login', 'detail', 'cart', 'mine']:
        src = args.source / f'mall_{name}.png'
        if not src.exists():
            continue
        with Image.open(src) as shot:
            if args.no_crop:
                images[f'page_{name}'] = shot.copy()
            else:
                left, top, right, bottom = args.crop
                if not (0 <= left < right <= shot.width and 0 <= top < bottom <= shot.height):
                    raise ValueError(f'{src} 尺寸为 {shot.size}，裁剪越界，请指定 --crop 或 --no-crop')
                images[f'page_{name}'] = shot.crop(args.crop)
    args.output.mkdir(parents=True, exist_ok=True)
    for name in images:
        path = args.output / f'{name}.png'
        if path.exists() or path.is_symlink():
            raise ValueError(f'文件已存在：{path}')
    for name, image in images.items():
        with (args.output / f'{name}.png').open('xb') as stream:
            image.save(stream, format='PNG')
    print('diagrams done ->', args.output, ', '.join(images))

# ---- 图1-1 业务流程图（蛇形两行）----
def flow(font):
    W, H = 1560, 560
    im = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(im)
    steps = ['浏览首页', '查看商品详情', '加入购物车', '登录/注册', '去结算', '提交订单', '支付', '下单完成']
    bw, bh, gap = 282, 104, 108
    x0 = (W - 4 * bw - 3 * gap) / 2
    for i, s in enumerate(steps):
        row, col = divmod(i, 4)
        x = x0 + (col if row == 0 else 3 - col) * (bw + gap)
        y = 100 + row * 232
        d.rounded_rectangle([x, y, x + bw, y + bh], 16, fill=SOFT, outline=BRAND, width=3)
        d.text((x + bw / 2, y + bh / 2), s, font=font(34), fill=INK, anchor='mm')
        if col < 3:
            edge = x if row else x + bw
            arrow(d, (edge, y + bh / 2), (edge + (-gap if row else gap), y + bh / 2))
        elif row == 0:
            arrow(d, (x + bw / 2, y + bh), (x + bw / 2, y + 232))
    return im

# ---- 图1-2 功能架构图 ----
def arch(font):
    W, H = 1560, 660
    im = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(im)
    mods = [('首页', ['搜索栏', '轮播Banner', '今日推荐', '底部导航']),
        ('登录', ['手机号/密码', '验证码登录', '第三方登录', '协议与条款']),
        ('商品详情', ['规格选择', '用户评价', '加入购物车', '立即购买']),
        ('购物车', ['商品勾选', '数量步进器', '优惠券行', '去结算']),
        ('我的', ['订单入口', '收货地址', '联系客服', '退出登录'])]
    mw, gap = 264, 36
    x0 = (W - (mw * 5 + gap * 4)) / 2
    d.rounded_rectangle([W / 2 - 170, 26, W / 2 + 170, 90], 10, fill=BRAND)
    d.text((W / 2, 58), '茶小满奶茶商城', font=font(32), fill='white', anchor='mm')
    d.line([(W / 2, 90), (W / 2, 130)], fill=LINE, width=2)
    d.line([(x0 + mw / 2, 130), (x0 + 4 * (mw + gap) + mw / 2, 130)], fill=LINE, width=2)
    for i, (m, leaves) in enumerate(mods):
        x = x0 + i * (mw + gap)
        d.line([(x + mw / 2, 130), (x + mw / 2, 156)], fill=LINE, width=2)
        d.rounded_rectangle([x, 156, x + mw, 224], 10, fill=SOFT, outline=BRAND, width=2)
        d.text((x + mw / 2, 190), m, font=font(30), fill=BRAND, anchor='mm')
        for j, leaf in enumerate(leaves):
            y = 252 + j * 96
            d.rounded_rectangle([x + 12, y, x + mw - 12, y + 68], 8, fill='white', outline=LINE, width=2)
            d.text((x + mw / 2, y + 34), leaf, font=font(27), fill=INK, anchor='mm')
    return im

# ---- 图1-3 线框流程图（5 个迷你线框 + 跳转箭头）----
def draw_frame(d, font, name, x, y0, fw, fh):
    mid = x + fw / 2
    left, right = x + 14, x + fw - 14
    d.rounded_rectangle([x, y0, x + fw, y0 + fh], 16, outline=INK, width=2)
    d.rectangle([x + 10, y0 + 10, x + fw - 10, y0 + 34], fill=SOFT, outline=LINE)
    d.text((x + fw / 2, y0 + 22), '9:41  5G', font=font(14), fill=INK, anchor='mm')
    if name == '首页':
        d.rectangle([x + 14, y0 + 46, x + fw - 14, y0 + 74], outline=LINE)
        d.rectangle([x + 14, y0 + 84, x + fw - 14, y0 + 154], fill=SOFT, outline=LINE)
        d.rectangle([left, y0 + 164, mid - 6, y0 + 250], outline=LINE)
        d.rectangle([mid + 6, y0 + 164, right, y0 + 250], outline=LINE)
        d.rectangle([x + 14, y0 + fh - 42, x + fw - 14, y0 + fh - 12], fill=SOFT, outline=LINE)
        d.text((x + fw / 2, y0 + fh - 27), '首页 · 购物车 · 我的', font=font(13), fill=INK, anchor='mm')
    elif name == '商品详情':
        d.rectangle([x + 14, y0 + 46, x + fw - 14, y0 + 190], fill=SOFT, outline=LINE)
        d.text((x + fw / 2, y0 + 118), '商品主图', font=font(16), fill=INK, anchor='mm')
        d.rectangle([x + 14, y0 + 200, x + fw - 14, y0 + 228], outline=LINE)
        d.rectangle([x + 14, y0 + 238, x + fw - 14, y0 + 266], outline=LINE)
        d.rectangle([left, y0 + fh - 60, mid - 6, y0 + fh - 16], fill=SOFT, outline=LINE)
        d.rectangle([mid + 6, y0 + fh - 60, right, y0 + fh - 16], fill=BRAND)
        d.text(((left + mid - 6) / 2, y0 + fh - 38), '加入购物车', font=font(15), fill=INK, anchor='mm')
        d.text(((mid + 6 + right) / 2, y0 + fh - 38), '立即购买', font=font(15), fill='white', anchor='mm')
    elif name == '购物车':
        for j in range(3):
            yy = y0 + 50 + j * 84
            d.rectangle([x + 14, yy, x + fw - 14, yy + 70], outline=LINE)
            d.rectangle([x + 22, yy + 10, x + 62, yy + 60], fill=SOFT, outline=LINE)
            d.text((x + 42, yy + 35), '图', font=font(14), fill=INK, anchor='mm')
            d.rectangle([x + 72, yy + 12, x + fw - 22, yy + 26], outline=LINE)
            d.rectangle([x + 72, yy + 34, x + 130, yy + 58], outline=LINE)
            d.rectangle([x + fw - 86, yy + 38, x + fw - 22, yy + 58], outline=LINE)
        d.rectangle([x + 14, y0 + fh - 60, x + fw - 14, y0 + fh - 16], fill=BRAND)
        d.text((x + fw / 2, y0 + fh - 38), '全选 · 去结算', font=font(16), fill='white', anchor='mm')
    elif name == '登录':
        d.rectangle([x + fw / 2 - 34, y0 + 56, x + fw / 2 + 34, y0 + 124], fill=SOFT, outline=BRAND, width=2)
        d.text((x + fw / 2, y0 + 90), '茶', font=font(30), fill=BRAND, anchor='mm')
        d.rectangle([x + 26, y0 + 150, x + fw - 26, y0 + 186], outline=LINE)
        d.text((x + fw / 2, y0 + 168), '请输入手机号', font=font(14), fill=INK, anchor='mm')
        d.rectangle([x + 26, y0 + 198, x + fw - 26, y0 + 234], outline=LINE)
        d.text((x + fw / 2, y0 + 216), '请输入密码', font=font(14), fill=INK, anchor='mm')
        d.rectangle([x + 26, y0 + 258, x + fw - 26, y0 + 302], fill=BRAND)
        d.text((x + fw / 2, y0 + 280), '登录', font=font(18), fill='white', anchor='mm')
    else:
        d.rounded_rectangle([x + fw / 2 - 36, y0 + 52, x + fw / 2 + 36, y0 + 124], 34, fill=SOFT, outline=LINE)
        d.text((x + fw / 2, y0 + 88), '头像', font=font(15), fill=INK, anchor='mm')
        for j in range(3):
            yy = y0 + 148 + j * 58
            d.rectangle([x + 22, yy, x + fw - 22, yy + 42], outline=LINE)
            d.text((x + 34, yy + 21), ['我的订单', '收货地址', '联系客服'][j], font=font(15), fill=INK, anchor='lm')
        d.text((x + fw / 2, y0 + fh - 40), '退出登录', font=font(14), fill=INK, anchor='mm')
    d.text((x + fw / 2, y0 + fh + 34), name, font=font(22), fill=BRAND, anchor='mm')

def wireflow(font):
    im = Image.new('RGB', (1560, 560), 'white'); d = ImageDraw.Draw(im)
    frames = ['首页', '商品详情', '购物车', '登录', '我的']
    fw, fh, gap = 240, 400, 42
    x0 = (im.width - (fw * 5 + gap * 4)) / 2
    y0 = 60
    for i, name in enumerate(frames):
        x = x0 + i * (fw + gap)
        draw_frame(d, font, name, x, y0, fw, fh)
        if i < len(frames) - 1:
            arrow(d, (x + fw + 6, y0 + fh / 2), (x + fw + gap - 6, y0 + fh / 2))
    return im


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='生成业务流程、架构与线框图，可同时裁剪商城截图。')
    parser.add_argument('source', nargs='?', type=Path, default=Path('.'), help='截图目录')
    parser.add_argument('output', nargs='?', type=Path, default=Path('.'), help='输出目录')
    parser.add_argument('--font', default=os.getenv('AXURE_FONT'), help='中文字体路径（默认自动查找）')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--crop', nargs=4, type=int, default=CROP, metavar=('LEFT', 'TOP', 'RIGHT', 'BOTTOM'))
    group.add_argument('--no-crop', action='store_true', help='原样使用已裁剪截图')
    try:
        save_diagrams(parser.parse_args())
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
