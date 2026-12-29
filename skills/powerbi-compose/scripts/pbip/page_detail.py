"""从报表 WebView 读取可见单元格。滚动区不推断未渲染的行。"""

import re


def validate_detail(plan):
    matrix = plan.get('matrix')
    if 'matrix' in plan:
        if (not isinstance(matrix, dict) or set(matrix) != {'page', 'visual', 'slicers', 'expect'}
                or 'sequence' in plan or not isinstance(matrix['slicers'], dict) or len(matrix['slicers']) != 2
                or not isinstance(matrix['expect'], list) or not matrix['expect']
                or not all(isinstance(k, str) and k.strip() for k in
                           [matrix['page'], matrix['visual'], *matrix['slicers'], *matrix['slicers'].values(), *matrix['expect']])):
            raise ValueError('matrix 需要 page、visual、两个 slicers 和非空 expect 字符串数组，不能同时指定 sequence')
    for k in ('focus', 'expanded', 'forecasts', 'visibleOnly'):
        values = plan.get(k, [])
        if (not isinstance(values, list) or not all(isinstance(v, str) and re.fullmatch(r'[^/]+/[^/]+', v) for v in values)
                or len(set(values)) != len(values)):
            raise ValueError(f'{k} 需要不重复的 page/visual 数组')


def matrix_states(matrix):
    (a, x), (b, y) = matrix['slicers'].items()
    return [('初始', None), ('选择 A', [a,x]), ('选择 B', [b,y]), ('清除 B', [b,'']), ('清除 A', [a,''])]


def targets(plan, page, name):
    return [v.split('/')[1] for v in plan.get(name, []) if v.split('/')[0] == page]


def forecast_properties(visual):
    obj, = visual['objects']['forecast']
    transform = obj['properties']['transform']
    if transform['algorithm'] != 'Forecast' or obj['properties']['show']['expr']['Literal']['Value'] != 'true':
        raise ValueError('原生预测未启用')
    return {p['Name']: p['Literal']['Value'] for p in transform['parameters']}


READ_DETAIL = '''() => [...document.querySelectorAll('div.displayArea visual-container')].map((v,index)=>{
 const visible=e=>e.getClientRects().length && getComputedStyle(e).visibility!=='hidden';
 const list=s=>[...v.querySelectorAll(s)].filter(visible);
 const text=e=>e.innerText?.trim() || e.textContent?.trim() || '';
 const cells=list('[role=gridcell],[role=rowheader],[role=columnheader]');
 const scroll=list('[role=scrollbar],.scroll-bar,.scrollBar,.scrollbar,.scroll-bar-part-bar,.scroll-bar-container,.scrollable').some(e=>e.offsetHeight>3 && e.offsetWidth>3);
 const cut=cells.filter(e=>e.clientWidth && e.scrollWidth>e.clientWidth+2).map(text).filter(Boolean);
 return {index,cells:cells.map(text),text:v.innerText,scroll,cut,
  errors:list('.visualError,.visual-error,[role=alert]').map(text).filter(Boolean),
  levels:[...new Set(list('[role=rowheader]').map(e=>e.getAttribute('data-query-ref')).filter(Boolean))],
   expanded:list('[aria-expanded=true],.collapse-icon,[aria-label*=折叠],[title*=折叠],.expandCollapseButton [aria-label="已扩展"]').length,
  forecast:list('path.forecast-line').map(e=>e.getAttribute('d')),
  interval:list('path.forecast-error-range').some(e=>e.getAttribute('d'))};
})'''


def select_visible(session, index, value):
    from pbidriver import cli
    page = session.report
    slicer = cli.SlicerList(page, index)
    items = [i for i in slicer.state()['items'] if (i['label'] == value if value else i['selected'])]
    if len(items) != 1:
        raise ValueError(f'切片器 {index} 无唯一可见选项 {value!r}')
    # 坐标只用于当前 WebView 的 CDP，取自本轮 DOM，不操作系统光标。
    page.mouse.click(items[0]['x'], items[0]['y'])
    if not cli.settle(page, 45)['settled']:
        raise ValueError('切片器操作未稳定')


def verify_detail(frame, page, plan, matrix, selected, previous):
    detail = frame.get('detail', {})
    name = page['page']
    # 旧版卡片计划没有采集表格，仍允许仅复判其声明的卡片。
    if 'detail' in frame or plan.keys() & {'matrix', 'visibleOnly', 'expanded', 'forecasts', 'focus'}:
        for vis, kind in page.get('visuals', {}).items():
            if kind in ('tableEx', 'pivotTable') and not any(detail.get(vis, {}).get('cells', [])):
                raise ValueError(f'{name}/{vis} 缺少表格或矩阵可见单元格，需人工复核')
    for vis, data in detail.items():
        if data['errors']:
            raise ValueError(f'{name}/{vis} 视觉错误 {data["errors"]}')
        if (data['scroll'] or data['cut']) and vis not in targets(plan, name, 'visibleOnly'):
            raise ValueError(f'{name}/{vis} 滚动区未覆盖或单元格截断，需人工复核')
    for vis in targets(plan, name, 'forecasts'):
        cfg = page['forecast'][vis]
        length = int(cfg['ForecastLength'].removesuffix('D'))
        if not detail[vis]['interval'] or not any(d and d.count('L') >= length for d in detail[vis]['forecast']):
            raise ValueError(f'{name}/{vis} 未见完整预测线及区间')
    for vis in targets(plan, name, 'expanded'):
        if not detail[vis]['expanded'] and len(detail[vis].get('levels', [])) < 2:
            raise ValueError(f'{name}/{vis} 未见展开层级')
    if not matrix:
        return
    if frame['action']:
        key, value = frame['action']
        selected[key] = [value] if value else []
    if frame['selected'] != selected:
        raise ValueError('双切片器实际选项与预期不符')
    data = detail[matrix['visual']]
    if not data['cells']:
        raise ValueError('没有可见矩阵单元格')
    state = tuple(tuple(v) for v in selected.values())
    if state in previous and previous[state] != data['cells']:
        raise ValueError('清除后未恢复对应状态的矩阵读数')
    previous[state] = data['cells']
    if all(state):
        values = [v for v in data['cells'] if v]
        expected = matrix['expect']
        if not any(values[i:i+len(expected)] == expected for i in range(len(values))):
            raise ValueError(f'矩阵未找到连续读数 {expected}')
