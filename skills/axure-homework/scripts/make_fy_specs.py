#!/usr/bin/env python3
# 生成学生乙的 4 个变体 spec：奶茶商城 / 文具购物车 / 山居酒店官网 / 骏达云仓后台
# 策略：json 载入 -> 字符串值按映射替换(最长优先) -> 表达式数值替换 -> 颜色替换 -> 落盘
import argparse
import json
import re
from pathlib import Path

def walk_strings(node, fn):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ('src', 'path', 'url', 'href'):
                continue
            if isinstance(v, str):
                node[k] = fn(v)
            else:
                walk_strings(v, fn)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            if isinstance(v, str):
                node[i] = fn(v)
            else:
                walk_strings(v, fn)

def walk_expr_numbers(node, num_map):
    """把 {"op":"*","left":..,"right":29.9} 里的数值按映射替换"""
    if isinstance(node, dict):
        if 'op' in node:
            for side in ('left', 'right'):
                value = node.get(side)
                if type(value) in (int, float) and value in num_map:
                    node[side] = num_map[value]
        for v in node.values():
            walk_expr_numbers(v, num_map)
    elif isinstance(node, list):
        for v in node:
            walk_expr_numbers(v, num_map)

def transform(src, repl=None, colors=None, nums=None, regex=None):
    with src.open(encoding='utf-8') as stream:
        s = json.load(stream)
    if not isinstance(s, dict):
        raise ValueError(f'{src} 顶层必须为 JSON 对象')
    # 单次匹配，避免新文案再次被当成旧文案替换。
    repl = repl or {}
    keys = sorted(repl, key=len, reverse=True)
    pattern = re.compile('|'.join(re.escape(k) for k in keys)) if keys else None
    def rep(t):
        if pattern:
            t = pattern.sub(lambda m: repl[m[0]], t)
        if regex:
            for pat, b in regex:
                t = re.sub(pat, b, t, flags=re.DOTALL)
        return colors.get(t.upper(), t) if colors else t
    walk_strings(s, rep)
    if nums:
        walk_expr_numbers(s, nums)
    return s

# ============ 1. 商城：鲜果到家 -> 茶小满（奶茶） ============
MALL = {
    '鲜果到家商城原型': '茶小满奶茶商城原型',
    '鲜果到家自营旗舰店': '茶小满自营旗舰店',
    '欢迎来到鲜果到家': '欢迎来到茶小满',
    '鲜果到家': '茶小满',
    '搜索水果 / 产地 / 品牌': '搜索奶茶 / 小料 / 门店',
    '应季鲜果 5 折起': '人气奶茶 5 折起',
    '丹东红颜草莓 2斤': '珍珠奶茶 大杯',
    '丹东红颜草莓': '珍珠奶茶',
    '海南小米蕉 9斤': '生椰拿铁 大杯',
    '赣南脐橙 5斤装 单果80-90mm 新鲜现摘 产地直发': '杨枝甘露 中杯 芒果西柚粒 酸甜清爽 现摇现做',
    '赣南脐橙 5斤装': '杨枝甘露 中杯',
    '阳光玫瑰葡萄': '茉莉奶绿',
    '商品卡-丹东草莓': '商品卡-珍珠奶茶',
    '商品卡-海南香蕉': '商品卡-生椰拿铁',
    '商品卡-赣南脐橙': '商品卡-杨枝甘露',
    '商品卡-阳光玫瑰': '商品卡-茉莉奶绿',
    '购物车项-脐橙': '购物车项-甘露',
    '购物车项-草莓': '购物车项-奶茶',
    '规格：5斤装 / 选中果': '规格：大杯 / 五分糖',
    '规格：大果 30-35mm': '规格：标准冰 / 五分糖',
    '规格：选中果 80-90mm': '规格：去冰 / 三分糖',
    '产地直送 · 当日达': '现摇现做 · 30分钟达',
    '坏果包赔 · 48小时发货 · 7天无理由': '空杯包退 · 30分钟送达 · 好评返券',
    '已满 59 元，可减 5 元运费': '已满 39 元，可减 3 元配送费',
    '新用户注册即享 15 元新人礼包': '新用户注册即享 12 元新人礼包',
    '138****2199 · 鲜果会员': '139****7245 · 茶小满会员',
    '送至：江西省 赣州市 信丰县（学生甲 138****2199）': '送至：湖南省 长沙市 岳麓区（学生乙 139****7245）',
    '送至：江西省赣州市 信丰县（现货）': '送至：湖南省长沙市 岳麓区（门店现做）',
    '果子很新鲜，个头均匀，甜度不错，包装也没有损坏，会回购。': '奶香很浓，珍珠Q弹有嚼劲，甜度刚好，杯口也没有洒漏，会回购。',
    '合计：¥74.90': '合计：¥29.00',
    '橙莓': '果茶', '橙': '茶', '莓': '咖', '葡': '柠', '蕉': '椰',
    '¥29.9  专区价': '¥13.5  会员价',
    '¥29.90': '¥14.00', '¥29.9': '¥13.5', '¥45.00': '¥15.00', '¥45.0': '¥15.0',
    '¥19.9': '¥9.9', '¥59.9': '¥33.9',
    '学生甲': '学生乙',
    '已售 2.1万 · 好评率 98%': '已售 1.8万 · 好评率 99%',
}
MALL_OPTIONS = dict(repl=MALL, colors={
    '#FF6B35': '#8A4B2F', '#FFF1E8': '#F7EFE6', '#FFD9C4': '#EBDCC9',
    '#8A2E00': '#4A2A17', '#B45309': '#8A5A2B', '#FFE3EA': '#EFE7DC',
    '#E8F7DC': '#EAF3E6', '#E8F1FF': '#EFF2F7',
}, nums={29.9: 14, 45: 15, 19.9: 9.9, 59.9: 33.9, 74.9: 29, 59: 39})

# ============ 2. 购物车：鲜果 -> 屿集文创（文具） ============
CART = {
    '丹东红颜草莓 2斤': '晨光优品中性笔 3支装',
    '徐香猕猴桃 6个': '和纸胶带套装 5卷',
    '海南贵妃芒 3斤': '亚克力收纳盒 三层',
    '海南小米蕉 9斤': '方格手账本 B6',
    '规格：大果 30-35mm': '规格：0.5mm 黑色',
    '规格：自然熟': '规格：和纸 可撕',
    '规格：选中果 80-90mm': '规格：三层 抽屉式',
    '再买 25.1 元可免运费，去凑单': '再买 23.3 元可免运费，去凑单',
    '¥29.90': '¥9.90', '¥19.90': '¥12.90', '¥45.00': '¥28.00',
    '¥15.9': '¥16.9', '¥22.9': '¥18.9', '¥26.9': '¥23.9',
    '猕猴桃': '胶带', '芒果': '收纳', '莓': '笔', '橙': '贴', '蕉': '本', '西瓜': '尺',
    '鲜果到家自营旗舰店 ›': '屿集文创自营旗舰店 ›',
    '鲜果到家自营旗舰店': '屿集文创自营旗舰店',
    '赣南脐橙 5斤装': '莫兰迪索引贴 6卷',
}
CART_OPTIONS = dict(repl=CART, colors={
    '#07C160': '#7C3AED', '#EAF9F0': '#F1EBFD', '#166534': '#5B21B6',
    '#9D174D': '#9D174D', '#B45309': '#B45309',
}, nums={29.9: 9.9, 19.9: 12.9, 45: 28, 15.9: 16.9, 22.9: 18.9, 26.9: 23.9, 25.1: 23.3})

# ============ 3. 企业官网：人间烟火 -> 栖云山居（文旅酒店） ============
SITE = {
    '人间烟火企业官网首页': '栖云山居企业官网首页',
    '人间烟火餐饮企业官方网站': '栖云山居文旅官方网站',
    '人间烟火餐饮管理有限公司': '栖云山居文旅管理有限公司',
    '欢迎来到人间烟火': '欢迎来到栖云山居',
    '人间烟火气，最抚凡人心': '山间云深处，推窗见青峰',
    '人间烟火网站': '栖云山居网站',
    '关注微信公众号「人间烟火」领取会员券': '关注微信公众号「栖云山居」领取住宿券',
    'Copyright © 2006-2025': 'Copyright © 2012-2025',
    '京ICP备00000000号': '湘ICP备00000000号',
    '传承经典味道 · 匠心烹饪每一餐': '山水之间 · 静享山居慢时光',
    '四大菜系体系 · 总有一款合你胃口': '四大主题院落 · 总有一处合你心意',
    '古法糖醋排骨': '云顶观景大床房',
    '手工荠菜馄饨': '森林双床房',
    '清蒸鲈鱼': '汤泉私汤房',
    '金汤佛跳墙': '云海景观套房',
    '杨枝甘露': '围炉烤茶体验',
    '黑松露牛肉炒饭': '山泉水足浴',
    '黑松露炒饭': '足浴',
    '菜品-古法糖醋排骨': '房型-云顶观景大床房',
    '菜品-手工荠菜馄饨': '房型-森林双床房',
    '菜品-清蒸鲈鱼': '房型-汤泉私汤房',
    '菜品-金汤佛跳墙': '房型-云海景观套房',
    '菜品-杨枝甘露': '体验-围炉烤茶',
    '菜品-黑松露炒饭': '体验-山泉水足浴',
    '菜品网格第二行': '房型网格第二行',
    '菜品网格': '房型网格',
    '菜品展示标题': '房型展示标题',
    '菜品展示区域': '房型展示区域',
    '菜品展示': '房型展示',
    '浏览更多菜品 >': '浏览更多房型 >',
    '浏览更多菜品': '浏览更多房型',
    '浏览更多按钮': '浏览更多按钮',
    '查看新菜': '查看更多',
    '人气主食': '人气房型',
    '招牌菜品': '特色房型',
    '特色菜品': '特色餐饮',
    '分类-四季时蔬': '分类-山景客房',
    '分类-招牌热菜': '分类-特色餐饮',
    '分类-海鲜河鲜': '分类-温泉汤泉',
    '分类-面点汤品': '分类-亲子乐园',
    '四季时蔬': '山景客房',
    '海鲜河鲜': '温泉汤泉',
    '面点汤品': '亲子乐园',
    '时令上新 · 春季菜单': '时令上新 · 春季养生宴',
    '经典锅物 现点现炒': '山泉水火锅 现点现做',
    '手工面点 慢炖例汤': '亲子套房 童趣满满',
    '基地直采 不时不食': '本地食材 不时不食',
    '每日直供 活鲜现杀': '每日直供 山泉活水',
    '今日现杀': '今日现熬',
    '山中鲜味，一口知春': '泉暖汤温，一宿知山',
    '从田间到餐桌，每一步都可追溯。后厨全程直播，欢迎监督。': '从预订到入住，每一步都可追溯。后厨全程直播，欢迎监督。',
    '农残检测日日公示': '客房卫生日日公示',
    '扫码可查产地批号': '扫码可查客房卫生档案',
    '服务热线：400-806-1995': '服务热线：400-806-2288',
    '地址：北京市朝阳区烟火街 1 号院': '地址：湖南省张家界市武陵源区云栖路 8 号',
    '宴席预订': '宴会预订',
    '餐厅会员': '山居会员',
    '导航-餐厅会员': '导航-山居会员',
    '页脚-餐厅会员': '页脚-山居会员',
    '导航-特色菜品': '导航-特色餐饮',
    '页脚-特色菜品': '页脚-特色餐饮',
    '¥58 / 份': '¥588 / 晚', '¥26 / 碗': '¥488 / 晚', '¥88 / 条': '¥888 / 晚',
    '¥128 / 位': '¥1288 / 晚', '¥22 / 杯': '¥128 / 位', '¥68 / 份': '¥168 / 位',
    '30年': '20年', '50+': '200+', '100+': '30万+',
    '直营门店': '主题客房',
    '月售 2000+': '月入住 2000+',
    '人间烟火': '栖云山居',
    '烟火': '山居',
}
SITE_OPTIONS = dict(repl=SITE, colors={
    '#C2453A': '#1F5F8B', '#A03E32': '#194F72', '#7A2E20': '#143C57',
    '#9D5348': '#3E7CA6', '#7A5C3A': '#4A6B85', '#6B5D50': '#5E7080',
    '#A08D79': '#8FA6B8', '#C9B8A3': '#B5C9D9', '#F9E0DC': '#E3EDF5',
    '#FBEFEC': '#F2F7FB', '#FBF0DC': '#EAF2F8', '#F6E3D4': '#DCE9F3',
    '#F5E6D3': '#E8F0F7', '#EDE4D7': '#E5EDF4', '#EFE9DA': '#EAF0F5',
    '#120D0B': '#0B1420', '#1C1512': '#12202E', '#2B2018': '#1A2A3A',
    '#3A2C20': '#24384A', '#B07C1F': '#B07C1F',
}, regex=[(r'汪曾祺说：.*?我们始终相', '「云深不知处，推窗见山。」栖云山居创立于 2012 年，从武陵源山脚一家十二间客房的山舍，到今天拥有四大主题院落、两百余间客房的山水度假品牌。我们始终相')])

# ============ 4. 后台中继器：大象云仓 -> 骏达云仓 ============
ADMIN = {
    '大象云仓后台系统': '骏达云仓后台系统',
    '大象云仓': '骏达云仓',
    '万森-厦门分仓': '骏达-长沙中心仓',
    '万森-福州饶朴': '骏达-湘潭分仓',
    '新花都抖音直通': '星辰抖音直发',
    '货主：全部/万森-福州饶朴/万森-厦门分仓': '货主：全部/骏达-湘潭分仓/骏达-长沙中心仓',
    '如：万森-福州饶朴': '如：骏达-湘潭分仓',
    '中通标快': '顺丰特快', '圆通速递': '京东标快', '申通快递': '德邦快递',
    '如：CK20241210309999': '如：JD20251220308888',
    '如：YT66276706999': '如：SF88117701999',
    '如：eII品牌纸箱（360*240*240mm）': '如：eII型加厚纸箱（360*240*240mm）',
    'II品牌纸箱（260*180*160mm）': 'II型加厚纸箱（260*180*160mm）',
    'IV品牌纸箱（300*200*200mm）': 'IV型加厚纸箱（300*200*200mm）',
    'eII品牌纸箱（360*240*240mm）': 'eII型加厚纸箱（360*240*240mm）',
    'CK2024121': 'JD2025122', 'YT66276706': 'SF88117701',
    '¥5.90': '¥6.50', '¥6.80': '¥7.30', '¥7.20': '¥7.80', '¥7.90': '¥8.60',
    '¥8.20': '¥9.20', '¥8.30': '¥9.80', '¥8.50': '¥10.50',
    '象': '骏',
}
ADMIN_OPTIONS = dict(repl=ADMIN, colors={
    '#3D7EFF': '#4F46E5', '#EBF1FF': '#EEF0FF', '#FDE9C8': '#E9E7FD',
    '#B45309': '#5B4FC0',
})

# 修复：data-add 的 id 字段巨型 concat 表达式树会触发 Axure 加载崩溃（finalizer AV），换成字面量
def _fix_add_id(spec):
    def objects(node):
        if isinstance(node, dict):
            yield node
            for value in node.values():
                yield from objects(value)
        elif isinstance(node, list):
            for value in node:
                yield from objects(value)

    used = {obj['id'] for obj in objects(spec) if isinstance(obj.get('id'), str)}
    number = 9999
    for obj in objects(spec):
        if obj.get('type') != 'data-add' or not isinstance(obj.get('rows'), list):
            continue
        for row in obj['rows']:
            if not isinstance(row, dict) or not isinstance(row.get('id'), dict):
                continue
            while f'JD{number}' in used:
                number += 1
            row['id'] = f'JD{number}'
            number += 1


VARIANTS = {'mall': MALL_OPTIONS, 'cart': CART_OPTIONS, 'site': SITE_OPTIONS, 'admin': ADMIN_OPTIONS}


def main():
    parser = argparse.ArgumentParser(description='从现有商城、购物车、官网、后台 spec 生成对应 FY 变体。')
    parser.add_argument('source', type=Path, nargs='?', default=Path('.'), help='源 spec 目录')
    parser.add_argument('output', type=Path, nargs='?', default=Path('.'), help='输出目录')
    parser.add_argument('--only', choices=VARIANTS, help='仅生成一种变体')
    args = parser.parse_args()
    results = {}
    try:
        for key in ([args.only] if args.only else VARIANTS):
            src = args.source / ('admin_spec_v3.json' if key == 'admin' else f'{key}_spec.json')
            dst = args.output / f'fy_{key}_spec.json'
            if dst.exists() or dst.is_symlink():
                raise ValueError(f'文件已存在：{dst}')
            spec = transform(src, **VARIANTS[key])
            if key == 'admin':
                _fix_add_id(spec)
            results[dst] = json.dumps(spec, ensure_ascii=False, indent=1, allow_nan=False)
        args.output.mkdir(parents=True, exist_ok=True)
        for dst, text in results.items():
            with dst.open('x', encoding='utf-8') as stream:
                stream.write(text)
            print('written', dst)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
