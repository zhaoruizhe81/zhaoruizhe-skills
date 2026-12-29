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
    for k in ('focus', 'expanded', 'forecasts', 'visibleOnly', 'fullTables'):
        values = plan.get(k, [])
        if (not isinstance(values, list) or not all(isinstance(v, str) and re.fullmatch(r'[^/]+/[^/]+', v) for v in values)
                or len(set(values)) != len(values)):
            raise ValueError(f'{k} 需要不重复的 page/visual 数组')
    if set(plan.get('fullTables', [])) & set(plan.get('visibleOnly', [])):
        raise ValueError('同一视觉不可同时声明 fullTables 和 visibleOnly')
    empty = plan.get('expectedEmpty', {})
    if not isinstance(empty, dict) or (empty and not matrix):
        raise ValueError('expectedEmpty 需要双切片器计划和目标表名')
    for vis, rule in empty.items():
        if (not vis or '/' in vis or vis == matrix['visual'] or not isinstance(rule, dict)
                or set(rule) != {'steps', 'headers'} or not isinstance(rule['steps'], list)
                or not rule['steps'] or not all(s in ('选择 A', '选择 B', '清除 B') for s in rule['steps'])
                or len(set(rule['steps'])) != len(rule['steps']) or not isinstance(rule['headers'], list)
                or not rule['headers'] or not all(isinstance(h, str) and h.strip() for h in rule['headers'])
                or f"{matrix['page']}/{vis}" in plan.get('fullTables', [])):
            raise ValueError(f'{vis} 预期空表需指定筛选步骤和完整表头')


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
 const rows=list('[role=row]').map(row=>{
   const items=cells.filter(e=>e.closest('[role=row]')===row);
   const indices=role=>items.filter(e=>e.getAttribute('role')===role && !e.querySelector('input[type=checkbox]')).map(e=>cells.indexOf(e));
   return {headers:indices('rowheader'),values:indices('gridcell'),
     total:items.some(e=>/^(总计|合计|小计|grand total|total|subtotal)$/i.test(text(e)) ||
       /(^|[-_ ])(grand)?(sub)?total($|[-_ ])/i.test(e.className))};
 }).filter(r=>r.values.length);
 const scroll=list('[role=scrollbar],.scroll-bar,.scrollBar,.scrollbar,.scroll-bar-part-bar,.scroll-bar-container,.scrollable').some(e=>e.offsetHeight>3 && e.offsetWidth>3);
 const cut=cells.filter(e=>!e.querySelector('input[type=checkbox]') && !e.classList.contains('visually-hidden') && e.clientWidth && e.scrollWidth>e.clientWidth+2).map(text).filter(Boolean);
  return {index,cells:cells.map(text),rows,text:v.innerText,scroll,cut,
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


def grid_rows(data):
    cells = data.get('cells', [])
    seen, result = set(), []
    for row in data.get('rows', []):
        indices = row['headers'] + row['values']
        if (not row['values'] or type(row['total']) is not bool or
                any(type(i) is not int or not 0 <= i < len(cells) or i in seen for i in indices)
                or len(set(indices)) != len(indices)):
            raise ValueError('表格单元格索引异常')
        seen.update(indices)
        if not row['total'] and any(cells[i].strip() not in ('', '选择行', 'Select row') for i in row['values']):
            result.append([cells[i] for i in indices])
    return result


def verify_detail(frame, page, plan, matrix, selected, previous):
    detail = frame.get('detail', {})
    name = page['page']
    for vis, kind in page.get('visuals', {}).items():
        empty = plan.get('expectedEmpty', {}).get(vis) if matrix else None
        if empty and frame['step'] in empty['steps']:
            data = detail.get(vis, {})
            if data.get('rows') != [] or data.get('cells') != empty['headers']:
                raise ValueError(f'{name}/{vis} {frame["step"]} 应为空表且表头完整')
        elif kind in ('tableEx', 'pivotTable') and not grid_rows(detail.get(vis, {})):
            raise ValueError(f'{name}/{vis} 缺少表格或矩阵可见单元格的数据行证据，需重新采集或人工复核')
    for vis, data in detail.items():
        if data['errors']:
            raise ValueError(f'{name}/{vis} 视觉错误 {data["errors"]}')
        if vis in targets(plan, name, 'fullTables'):
            from .grid import verify_grid
            try:
                verify_grid(data)
            except ValueError as exc:
                raise ValueError(f'{name}/{vis} {exc}') from exc
        elif (data['scroll'] or data['cut']) and vis not in targets(plan, name, 'visibleOnly'):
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
