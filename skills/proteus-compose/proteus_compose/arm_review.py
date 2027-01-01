"""Recalculate STM32 results from raw events, without the CPU backend."""
from collections import defaultdict
import struct

from .evidence_io import sha
from . import arm_bus, arm_display, arm_motors, arm_sensors, peripherals
from .arm_backend import flash_data, touches_word
from .arm_gpio import label
from .engine import require


def validate(events, plan, *, require_activity=True):
    end = plan.duration_ms * 1000
    last = 0
    require(isinstance(events, list) and events, '事件为空')
    reset, writes = [], {}
    f4clock = None
    for e in events:
        require(isinstance(e, dict) and isinstance(e.get('kind'), str) and type(e.get('atUs')) is int
                and last <= e['atUs'] <= end, '非法事件或时间倒序')
        last = e['atUs']
        if e['kind'] == 'reset':
            reset.append(e)
        if plan.f401 and e['kind'] == 'clock':
            from .arm_f401_clocks import tree
            f4clock = tree(e['cfgr'], plan.hse, e['pllcfgr'], e['dckcfgr'],
                           pll_ready=bool(e['cr'] & (1 << 25)))
            require(all(e.get(k) == v for k, v in f4clock.items()), 'F401 RCC 寄存器与时钟树记录不符')
        if plan.f401 and e['kind'] in ('systick', 'timer'):
            key = 'hclkHz' if e['kind'] == 'systick' else 'tim2Hz'
            require(f4clock and e[key] == f4clock[key], 'F401 计时器与输入时钟不符')
        if e['kind'] == 'store':
            address, size, value = e['address'], e['size'], e['value']
            require(size in (1,2,4) and any(touches_word(address, size, p) for p in plan.watch)
                    and 0 <= value < 1 << (size*8),
                    'RAM 写入记录无效')
            writes.update(enumerate(value.to_bytes(size, 'little'), address))
        if e['kind'] == 'gpio':
            require(e['pin'] in plan.pads and e['level'] in (0, 1, None) and 0 <= e['mode'] <= 15
                    and e['drive'] in (None, 0, 1) and e['odr'] in (0, 1), 'GPIO 证据损坏')
    require(not plan.f401 or f4clock, '缺少 F401 时钟树记录')
    blob = flash_data(plan.image, plan.flash_bytes)
    sp, pc = struct.unpack_from('<II', blob)
    require(len(reset) == 1 and reset[0]['atUs'] == 0 and reset[0]['sp'] == sp and reset[0]['pc'] == pc-1
            and reset[0]['reset'] == pc and reset[0]['flashSha256'] == sha(blob), '复位向量、SP 或 Flash 回读不符')
    require(last == end and events[-1]['kind'] == 'end' and events[-1]['instructions'] > 0
            and sum(r['kind'] == 'end' for r in events) == 1, '缺少采样终点或提前停机')
    pc = events[-1]['pc']
    require(type(pc) is int and not pc % 2 and (pc in plan.image or
            (plan.image.get(pc-2), plan.image.get(pc-1)) == (0x30, 0xbf)), '停止地址不在已装载代码内')
    ram = [r for r in events if r['kind'] == 'ram']
    require([r['address'] for r in ram] == plan.watch and all(
        r['atUs'] == end and type(r['written']) is bool and type(r['value']) is int
        and 0 <= r['value'] <= 0xffffffff for r in ram), '结束时 RAM 记录缺失、重复或损坏')
    for r in ram:
        p = r['address']
        full = all(i in writes for i in range(p, p+4))
        require(full == r['written'] and all(writes.get(p+i, v) == v
                for i, v in enumerate(r['value'].to_bytes(4,'little'))), 'RAM 终值与实际写入不符')
    require(not require_activity or any(r['kind'] in ('port','store','irq') for r in events), '缺少启动证据')
    arm_bus.verify_models(plan.bus, events, f401=plan.f401)


def _waves(events):
    result = defaultdict(lambda: [[0, None]])
    for e in events:
        if e['kind'] != 'gpio':
            continue
        channel = result[e['pin']]
        if channel[-1][0] == e['atUs']:
            channel.pop()
        if not channel or channel[-1][1] != e['level']:
            channel.append([e['atUs'], e['level']])
    return result


def _value(wave, at):
    return next((v for t,v in reversed(wave) if t <= at), None)


def _inputs(events, plan, waves):
    actual = [e for e in events if e['kind'] == 'input']
    require(len(actual) == len(plan.actions), '动作记录数量与场景不一致')
    checks = []
    for i, (a,e) in enumerate(zip(plan.actions, actual)):
        at, pin = a['requestedUs'], a['pin']
        require(all(k in e and e[k] == v for k,v in a.items()) and e['atUs'] == at,
                f'动作 {i} 的身份、顺序或时间不符')
        result = dict(index=i, atUs=at, pin=pin, confirmed=False)
        if 'row' in a:
            # A key pressed on an inactive row is observable at the next scan, not at injection.
            stop = next((x['requestedUs'] for x in plan.actions[i+1:] if x.get('key') == a['key']),
                        plan.duration_ms*1000)
            bit = 1 << int(pin[2:])
            target = int(a['state'] == 'released')
            for r in events:
                if r['kind'] != 'idr' or r['port'] != pin[:2] or not at <= r['atUs'] < stop:
                    continue
                if _value(waves[a['row']], r['atUs']) != 0 or not r['known'] & bit:
                    continue
                level = int(bool(r['value'] & bit))
                result.update(readUs=r['atUs'], level=level, confirmed=level == target and
                              _value(waves[pin], r['atUs']) == target)
                break
        else:
            level = _value(waves[pin], at)
            confirmed = (e['mode'] in (4,8) and level in (0,1) and level == e['level'] and
                         (a['drive'] is None or level == a['drive']) and
                         any(g['kind']=='gpio' and g['pin']==pin and g['atUs']==at
                             and g['drive']==a['drive'] and g['level']==level for g in events))
            result.update(level=level, confirmed=confirmed)
        checks.append(result)
    return checks


def _result(actual, diff=None, gap=None):
    if gap:
        return dict(status='untested', reason=gap, actual=actual)
    return dict(status='fail' if diff else 'pass', actual=actual, firstDifference=diff)


def _difference(at, kind, expected, actual):
    return dict(atUs=at, kind=kind, expected=expected, actual=actual)


def _compare(r, e, fields):
    for k in fields:
        if r[k] != e[k]:
            return _difference(e['atUs'], k, r[k], e[k])


def _timer(r, events):
    systick = r['type'] == 'systick'
    kind = 'systick' if systick else 'overflow'
    field = 'reload' if systick else 'timer'
    config = [e for e in events if e['kind'] == ('systick' if systick else 'timer')]
    if not config:
        return _result({}, gap='没有计数器配置或时钟未启动')
    cfg = config[-1]
    keys = ('reload','hclkHz','divider') if systick else ('psc','arr','ccr','tim2Hz')
    if systick:
        start = max((e['atUs']+1 for e in config if any(e[k]!=cfg[k] for k in keys)), default=0)
        ns = (cfg[field]+1)*cfg['divider']*1e9/cfg['hclkHz']
    else:
        start = cfg['atUs']
        ns = (cfg['psc']+1)*(cfg['arr']+1)*1e9/cfg['tim2Hz']
    times = [e['atUs'] for e in events if e['kind']==kind and e['atUs'] >= start]
    actual = dict(config=cfg, theoreticalNs=ns, samples=len(times))
    if not systick:
        actual.update(frequencyHz=1e9/ns, dutyPercent=100*cfg['ccr']/(cfg['arr']+1))
    diff = _compare(r, cfg, ('reload',) if systick else ('psc','arr','ccr'))
    expected, tol = r['periodNs'], r['toleranceNs']
    if not diff and abs(ns-expected) > tol:
        diff = _difference(cfg['atUs'], 'periodNs', expected, ns)
    if len(times) < 3:
        return _result(actual, diff, None if diff else '缺少两个完整周期')
    periods = [1000*(b-a) for a,b in zip(times, times[1:])]
    actual.update(minNs=min(periods), maxNs=max(periods), meanNs=sum(periods)/len(periods))
    for t,p in zip(times[1:],periods):
        if not diff and (abs(p-expected)>tol or abs(p-ns)>1000):
            diff = _difference(t, 'measuredNs', expected, p)
            break
    return _result(actual, diff)


def _exti(r, events, waves):
    edges = [e for e in events if e['kind']=='exti' and e['pin']==r['pin']]
    actual = {'edges': len(edges), 'responses': []}
    if len(edges)!=r['count']:
        return _result(actual, _difference(events[-1]['atUs'], 'count', r['count'], len(edges)))
    for e in edges:
        t = e['atUs']
        if e['edge']!=r['edge']:
            return _result(actual, _difference(t,'edge',r['edge'],e['edge']))
        irq = next((x['atUs'] for x in events if x['kind']=='irq' and x['vector']==16+e['irq']
                    and t <= x['atUs'] <= t+r['withinUs']), None)
        signal = waves[r['responsePin']]
        before = _value(signal, t-1)
        response = next((a for a,v in signal if irq is not None and a>=irq and v in (0,1) and v!=before), None)
        if before is None:
            return _result(actual, gap='中断前输出未知')
        if response is None or response-t > r['withinUs']:
            if t+r['withinUs'] > events[-1]['atUs']:
                return _result(actual, gap='响应窗口超出轨迹')
            return _result(actual, _difference(t, 'irq' if irq is None else 'responseUs', r['withinUs'],
                                               None if response is None else response-t))
        actual['responses'].append(dict(edgeUs=t, irqUs=irq, latencyUs=response-t))
    return _result(actual)


def _port(r, waves):
    start, stop = r['fromMs']*1000, r['untilMs']*1000
    pins = {i: waves[r['port']+str(i)] for i in range(16) if r['mask'] & (1<<i)}
    last = {}
    for at in sorted({start, *(t for w in pins.values() for t,_ in w if start < t < stop)}):
        levels = {i:_value(w,at) for i,w in pins.items()}
        if None in levels.values():
            return _result(dict(atUs=at, levels=levels), gap='端口掩码含未知电平')
        value = sum(v<<i for i,v in levels.items())
        last = dict(atUs=at, value=value, mask=r['mask'])
        if value != r['value']:
            return _result(last, _difference(at,'port',r['value'],value))
    return _result(last)


def _judge(r, events, waves):
    kind = r['type']
    if kind == 'port':
        return _port(r, waves)
    if kind in ('systick','timer'):
        return _timer(r,events)
    if kind == 'exti':
        return _exti(r,events,waves)
    if kind == 'ram':
        e = next((e for e in events if e['kind']=='ram' and e['address']==r['address']), None)
        if e and r.get('written') is False:
            store = next((s for s in events if s['kind'] == 'store' and
                          touches_word(s['address'], s['size'], r['address'])), None)
            if store:
                return _result(dict(e, firstStore=store), _difference(store['atUs'], 'written', False, True))
            return _result(e)
        if not e or not e['written']:
            return _result(e, gap='固件未完整写入被观察的 RAM 字')
        return _result(e, _compare(r,e,('value',)))
    if kind == 'clock':
        cfg = next((e for e in reversed(events) if e['kind']=='clock'), None)
        if cfg is None:
            return _result({}, gap='无 RCC 记录')
        diff = _compare(r,cfg,('source','hclkHz','pclk1Hz','pclk2Hz','tim2Hz'))
        mux = ('HSI','HSE','PLL').index(cfg['source'])
        if (cfg['cfgr'] >> 2 & 3) != mux or not cfg['cr'] & (1 << (1,17,25)[mux]):
            diff = _difference(cfg['atUs'], 'RCC', 'RDY/SWS', cfg)
        return _result(cfg, diff)
    if kind in ('uart','i2c','spi'):
        return arm_bus.evaluate(r, events)
    if kind in ('adc','ds18b20','dht11'):
        return arm_sensors.evaluate(r, events)
    if kind in ('ssd1306','lcd1602'):
        return arm_display.evaluate(r, events)
    return arm_motors.evaluate(r, events)


def review(spec, mapping, plan, events):
    validate(events, plan)
    waves = _waves(events)
    inputs = _inputs(events, plan, waves)
    missing = next(((e['atUs'], e['index']) for e in inputs if not e['confirmed']), None)
    projected = {ep:[[t, None if v is None else f'{v:02X}'] for t,v in waves[label(mapping.pin(ep))]]
                 for d in mapping.devices.values() for ep in peripherals.endpoints(d)}
    results = []
    for i, r in enumerate(spec['expect']):
        if 'peripheral' in r:
            item = peripherals.evaluate_one(i,r,mapping.devices,projected,events[-1]['atUs'],missing)
        else:
            item = dict(index=i, type=r['type'], expected=r, **_judge(r,events,waves))
        if item.get('firstDifference'):
            diff = item['firstDifference']
            if 'index' in diff and 'peripheral' not in r:
                diff['itemIndex'] = diff['index']
            diff['index'] = i
        results.append(item)
    diffs = [i['firstDifference'] for i in results if i.get('firstDifference')]
    first = min(diffs, key=lambda d: d['atUs'] if d.get('atUs') is not None else float('inf'), default=None)
    statuses = {i['status'] for i in results}
    status = 'untested' if missing else 'fail' if 'fail' in statuses else 'untested' if 'untested' in statuses else 'pass'
    return dict(status=status, results=results, inputs=inputs, firstDifference=first)
