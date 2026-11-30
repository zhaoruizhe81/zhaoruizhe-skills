#!/usr/bin/env python3
# 原型说明文档配图生成：裁剪页面截图 + PIL 绘制业务流程图/功能架构图/线框流程图
# 用法: python3 make_diagrams.py <截图目录> <输出目录>
# 截图目录需含 mall_home/login/detail/cart/mine.png（2940x1912 全屏截图，按需改 CROP 坐标）
import sys, os, math
from PIL import Image, ImageDraw, ImageFont

SRC, OUT = sys.argv[1] if len(sys.argv) > 1 else '.', sys.argv[2] if len(sys.argv) > 2 else '.'
os.makedirs(OUT, exist_ok=True)
CROP = (816, 500, 1680, 1548)  # Axure 画布手机区域（物理像素，2x 逻辑）
for name in ['home', 'login', 'detail', 'cart', 'mine']:
    p = os.path.join(SRC, f'mall_{name}.png')
    if os.path.exists(p):
        Image.open(p).crop(CROP).save(os.path.join(OUT, f'page_{name}.png'))

FONT = '/System/Library/Fonts/Hiragino Sans GB.ttc'  # PingFang.ttc 部分系统读不到
def font(sz): return ImageFont.truetype(FONT, sz)
INK = (40, 36, 33); BRAND = (138, 75, 47); SOFT = (247, 239, 230); LINE = (190, 170, 150)

def arrow(d, p1, p2):
    d.line([p1, p2], fill=BRAND, width=3)
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    for da in (2.6, -2.6):
        d.line([p2, (p2[0] - 14 * math.cos(ang + da), p2[1] - 14 * math.sin(ang + da))], fill=BRAND, width=3)

# ---- 图1-1 业务流程图（蛇形两行）----
W, H = 1560, 560
im = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(im)
steps = ['浏览首页', '查看商品详情', '加入购物车', '登录/注册', '去结算', '提交订单', '支付', '下单完成']
bw, bh, gap = 160, 64, 40
x0, y1 = 40, 110
pos = []
for i, s in enumerate(steps):
    row, col = i // 4, i % 4
    x = x0 + (col if row == 0 else 3 - col) * (bw + gap)
    y = y1 + row * (bh + 110)
    pos.append((x, y, s))
for x, y, s in pos:
    d.rounded_rectangle([x, y, x + bw, y + bh], 12, fill=SOFT, outline=BRAND, width=2)
    d.text((x + bw / 2, y + bh / 2), s, font=font(22), fill=INK, anchor='mm')
for i in range(3):
    x, y, _ = pos[i]; x2, y2, _ = pos[i + 1]
    arrow(d, (x + bw, y + bh / 2), (x2, y2 + bh / 2))
xm, ym, _ = pos[3]
arrow(d, (xm + bw / 2, ym + bh), (xm + bw / 2, ym + bh + 55))
arrow(d, (pos[4][0] + bw / 2, pos[4][1]), (pos[4][0] + bw / 2, pos[4][1] - 55))
for i in range(4, 7):
    x, y, _ = pos[i]; x2, y2, _ = pos[i + 1]
    arrow(d, (x, y + bh / 2), (x2 + bw, y2 + bh / 2))
d.text((W / 2, 36), '图1-1 业务流程图', font=font(26), fill=INK, anchor='mm')
im.save(os.path.join(OUT, 'flow.png'))

# ---- 图1-2 功能架构图 ----
W, H = 1560, 660
im = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(im)
mods = [('首页', ['搜索栏', '轮播Banner', '今日推荐', '底部导航']),
        ('登录', ['手机号/密码', '验证码登录', '第三方登录', '协议与条款']),
        ('商品详情', ['规格选择', '用户评价', '加入购物车', '立即购买']),
        ('购物车', ['商品勾选', '数量步进器', '优惠券行', '去结算']),
        ('我的', ['订单入口', '收货地址', '联系客服', '退出登录'])]
mw, gap = 264, 36
x0 = (W - (mw * 5 + gap * 4)) / 2
d.rounded_rectangle([W / 2 - 170, 34, W / 2 + 170, 90], 10, fill=BRAND)
d.text((W / 2, 62), '茶小满奶茶商城', font=font(26), fill='white', anchor='mm')
for i, (m, leaves) in enumerate(mods):
    x = x0 + i * (mw + gap)
    d.line([(x + mw / 2, 90), (x + mw / 2, 130)], fill=LINE, width=2)
    d.line([(x0 + mw / 2, 130), (x0 + 4 * (mw + gap) + mw / 2, 130)], fill=LINE, width=2)
    d.line([(x + mw / 2, 130), (x + mw / 2, 156)], fill=LINE, width=2)
    d.rounded_rectangle([x, 156, x + mw, 210], 10, fill=SOFT, outline=BRAND, width=2)
    d.text((x + mw / 2, 183), m, font=font(24), fill=BRAND, anchor='mm')
    for j, leaf in enumerate(leaves):
        y = 232 + j * 62
        d.rounded_rectangle([x + 28, y, x + mw - 28, y + 46], 8, fill='white', outline=LINE, width=1)
        d.text((x + mw / 2, y + 23), leaf, font=font(20), fill=INK, anchor='mm')
d.text((W / 2, H - 26), '图1-2 功能架构图', font=font(26), fill=INK, anchor='mm')
im.save(os.path.join(OUT, 'arch.png'))

# ---- 图1-3 线框流程图（5 个迷你线框 + 跳转箭头）----
W, H = 1560, 560
im = Image.new('RGB', (W, H), 'white'); d = ImageDraw.Draw(im)
frames = ['首页', '商品详情', '购物车', '登录', '我的']
fw, fh, gap = 240, 400, 42
x0 = (W - (fw * 5 + gap * 4)) / 2
y0 = 60
for i, name in enumerate(frames):
    x = x0 + i * (fw + gap)
    d.rounded_rectangle([x, y0, x + fw, y0 + fh], 16, outline=INK, width=2)
    d.rectangle([x + 10, y0 + 10, x + fw - 10, y0 + 34], fill=SOFT, outline=LINE)
    d.text((x + fw / 2, y0 + 22), '9:41  5G', font=font(14), fill=INK, anchor='mm')
    if name == '首页':
        d.rectangle([x + 14, y0 + 46, x + fw - 14, y0 + 74], outline=LINE)
        d.rectangle([x + 14, y0 + 84, x + fw - 14, y0 + 154], fill=SOFT, outline=LINE)
        d.rectangle([x + 14, y0 + 164, x + (x + fw) / 2 - 6, y0 + 250], outline=LINE)
        d.rectangle([(x + fw) / 2 + 6, y0 + 164, x + fw - 14, y0 + 250], outline=LINE)
        d.rectangle([x + 14, y0 + fh - 42, x + fw - 14, y0 + fh - 12], fill=SOFT, outline=LINE)
        d.text((x + fw / 2, y0 + fh - 27), '首页 · 购物车 · 我的', font=font(13), fill=INK, anchor='mm')
    elif name == '商品详情':
        d.rectangle([x + 14, y0 + 46, x + fw - 14, y0 + 190], fill=SOFT, outline=LINE)
        d.text((x + fw / 2, y0 + 118), '商品主图', font=font(16), fill=INK, anchor='mm')
        d.rectangle([x + 14, y0 + 200, x + fw - 14, y0 + 228], outline=LINE)
        d.rectangle([x + 14, y0 + 238, x + fw - 14, y0 + 266], outline=LINE)
        d.rectangle([x + 14, y0 + fh - 60, x + (x + fw) / 2 - 6, y0 + fh - 16], fill=SOFT, outline=LINE)
        d.rectangle([(x + fw) / 2 + 6, y0 + fh - 60, x + fw - 14, y0 + fh - 16], fill=BRAND)
        d.text(((x + fw) / 2 + 6 + (fw / 2 - 20) / 2, y0 + fh - 38), '立即购买', font=font(15), fill='white', anchor='mm')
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
    if i < 4:
        arrow(d, (x + fw + 6, y0 + fh / 2), (x + fw + gap - 6, y0 + fh / 2))
d.text((W / 2, H - 26), '图1-3 线框流程图（页面跳转关系）', font=font(26), fill=INK, anchor='mm')
im.save(os.path.join(OUT, 'wireflow.png'))
print('diagrams done ->', OUT)
