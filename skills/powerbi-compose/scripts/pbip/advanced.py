"""按稳定的查询引用选择系列。显示别名和列号不参与选择。"""
from .visuals import lit, _axis_properties, _axis_field_type, make_projection, parse_ref


def rank_dax(member):
    p = _options('rank', member['rank'], ('category','measure','direction','count'))
    if 'dax' in member or p.get('direction') not in ('top','bottom') or type(p.get('count')) is not int or p['count'] < 1:
        raise ValueError('rank 需要 top/bottom 和正整数 count，不能同时写 dax')
    table, column = parse_ref(p.get('category', ''))
    _, name = parse_ref(p.get('measure', ''))
    if name.casefold() == member['name'].casefold():
        raise ValueError('rank 不能引用自身')
    field = "'" + table.replace("'", "''") + "'[" + column.replace(']', ']]') + ']'
    metric = '[' + name.replace(']', ']]') + ']'
    direction = 'DESC' if p['direction'] == 'top' else 'ASC'
    return (f'VAR __Pool = FILTER(ALLSELECTED({field}), NOT ISBLANK({field}) && NOT ISBLANK({metric}))\n'
            f'VAR __Chosen = TOPN({p["count"]}, __Pool, {metric}, {direction})\n'
            f'RETURN CALCULATE({metric}, KEEPFILTERS(__Chosen))')


def check_rank_refs(tables, idx):
    for table in tables:
        for measure in table.get('measures', []):
            if 'rank' in measure:
                rank_dax(measure)
                for role, kind in [('category','column'), ('measure','measure')]:
                    ref = measure['rank'][role]
                    if idx.get(parse_ref(ref), (None,))[0] != kind:
                        raise ValueError(f'rank.{role} 应引用 {kind}: {ref}')


def _options(name, obj, keys):
    if not isinstance(obj, dict) or obj.keys() - set(keys):
        raise ValueError(f'{name} 必须为对象，可用属性 {keys}')
    return obj


def _one(items, key, label):
    matches = [x for x in items if x['queryRef'] == key]
    if len(matches) != 1:
        raise ValueError(f'{label}: 未找到唯一绑定的 queryRef {key!r}')
    return matches[0]


def _forecast(value, state, idx, v, series):
    p = _options('forecast', value, ('length', 'unit', 'ignoreLast', 'confidence', 'series'))
    if (set(state) != {'Category', 'Y'} or len(series) != 1 or len(state['Category']['projections']) != 1
            or _axis_field_type(state['Category']['projections'][0]['field'], idx) != 'dateTime'
            or v.get('xAxis', {}).get('type') != 'continuous' or 'Measure' not in series[0]['field']):
        raise ValueError('forecast 需要单个连续日期轴和单个 Y 度量值')
    key = p.get('series', series[0]['queryRef'])
    _one(series, key, 'forecast.series')
    length, skip, confidence = p.get('length'), p.get('ignoreLast', 0), p.get('confidence', .95)
    if p.get('unit', 'points') != 'points' or type(length) is not int or length <= 0:
        raise ValueError('forecast.length 应为正整数，unit 仅支持 points')
    if type(skip) is not int or skip < 0 or type(confidence) not in (float, int) or not 0 < confidence < 1:
        raise ValueError('forecast.ignoreLast 应为非负整数，confidence 应在 0 到 1 之间')
    args = dict(Unit=7, ForecastLength=length, IgnoreLast=skip, ConfidenceLevel=confidence)
    transform = {'algorithm':'Forecast', 'parameters':[{'Literal':{'Value':f'{n}D'}, 'Name':k} for k,n in args.items()]}
    return [{'selector':{'metadata':key, 'id':'1'}, 'properties':{
        'show':lit('true'), 'displayName':lit("'预测 1'"), 'transform':transform}}]


def _formats(rules, kind, values, idx):
    if kind not in ('tableEx', 'pivotTable') or not isinstance(rules, list) or not rules:
        raise ValueError('conditionalFormats 需要表格或矩阵及非空规则数组')
    seen = set()
    for r in rules:
        _options('conditionalFormats', r, ('target','background','font','scope'))
        key = _one(values, r.get('target'), 'conditionalFormats.target')['queryRef']
        options = {'detail':1, 'totals':2, 'all':0}
        scope = r.get('scope','detail')
        if scope not in options or key in seen:
            raise ValueError('conditionalFormats 范围应为 detail/totals/all，每列只声明一次')
        seen.add(key)
        props = {}
        for name, prop in [('background','backColor'),('font','fontColor')]:
            if name in r:
                f = make_projection(r[name], None, False, idx)['field']
                if 'Measure' not in f:
                    raise ValueError(f'conditionalFormats.{name} 必须是颜色度量值')
                props[prop] = {'solid':{'color':{'expr':f}}}
        if not props:
            raise ValueError('conditionalFormats 缺少颜色度量值')
        yield {'selector':{'metadata':key,'data':[{'dataViewWildcard':{'matchingOption':options[scope]}}]},
               'properties':props}


def advanced(v, kind, state, idx):
    roles = {k: d['projections'] for k,d in state.items()}
    series = roles.get('Y', []) + roles.get('Y2', [])
    objects, query = {}, {}
    if 'secondaryAxis' in v:
        if kind == 'lineChart':
            raise ValueError('lineChart 只绑定 Y/Y2，Desktop 会丢弃组合图的 secondaryAxis 范围')
        if not roles.get('Y2') or not roles.get('Y'):
            raise ValueError('secondaryAxis 需要 Y 和 Y2')
        axis = _options('secondaryAxis', v['secondaryAxis'], ('start','end'))
        _, props = _axis_properties('secondaryAxis', axis)
        objects['valueAxis'] = [{'properties':{'secShow':lit('true'), **{'sec'+k.title():x for k,x in props.items()}}}]
    if 'lineStyles' in v:
        styles = v['lineStyles']
        if not isinstance(styles, dict) or not styles or kind not in ('lineChart','lineStackedColumnComboChart','lineClusteredColumnComboChart'):
            raise ValueError('lineStyles 需要折线图或组合图的线系列')
        for key, value in styles.items():
            _one(series if kind == 'lineChart' else roles.get('Y2', []), key, 'lineStyles')
            if value not in ('solid','dashed','dotted'):
                raise ValueError('lineStyles 只支持 solid、dashed、dotted')
            objects.setdefault('lineStyles', []).append({'properties':{'lineStyle':lit(f"'{value}'")},'selector':{'metadata':key}})
    if 'forecast' in v:
        if kind != 'lineChart' or 'sortBy' in v:
            raise ValueError('forecast 限折线图，自动按日期升序，不接受 sortBy')
        objects['forecast'] = _forecast(v['forecast'], state, idx, v, series)
        order = {'field':roles['Category'][0]['queryRef'], 'direction':'Ascending'}
    else:
        order = v.get('sortBy')
    if order is not None or 'sortBy' in v:
        _options('sortBy', order, ('field','direction'))
        direction = order.get('direction')
        if direction not in ('Ascending','Descending'):
            raise ValueError('sortBy.direction 应为 Ascending 或 Descending')
        item = _one([x for items in roles.values() for x in items], order.get('field'), 'sortBy')
        query['sortDefinition'] = {'sort':[{'field':item['field'], 'direction':direction}]}
    if 'conditionalFormats' in v:
        objects['values'] = list(_formats(v['conditionalFormats'],kind,roles.get('Values', []),idx))
    expansion = None
    if 'expandRows' in v:
        rows, depth = roles.get('Rows', []), v['expandRows']
        if kind != 'pivotTable' or type(depth) is not int or not 1 <= depth < len(rows):
            raise ValueError('expandRows 需为正整数且小于矩阵行层数')
        expansion = [{'roles':['Rows'], 'levels':[{'queryRefs':[x['queryRef']], 'identityKeys':[x['field']],
                                                   'isCollapsed':False} for x in rows[:depth]]}]
    return query, objects, expansion
