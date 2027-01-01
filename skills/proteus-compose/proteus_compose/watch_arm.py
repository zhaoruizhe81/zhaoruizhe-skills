"""Instruction-boundary snapshots separated from the original simulate trace."""
from .evidence_io import fingerprint
from .arm_backend import FLASH, SRAM
from .arm_review import validate
from .engine import require


def _locations(points):
    return {a for p in points if 'address' in p for a in range(p['address'], p['address']+p['bits']//8)}


class Observer:
    def __init__(self, points):
        self.locations = _locations(points)
        self.groups = {t: [p for p in points if p['atUs'] == t] for t in sorted({p['atUs'] for p in points})}
        self.next_us = min(self.groups)
        self.events = []
        self.stores = 0

    def store(self, machine, address, size, value, origin='instruction'):
        if self.locations.isdisjoint(range(address, address+size)):
            return
        require(self.stores < 100000, '写入记录超限，请缩短采集时间')
        self.stores += 1
        data = (value & ((1 << (8*size))-1)).to_bytes(size, 'little')
        self.events.append(dict(kind='store', tick=machine.time.now, pc=machine.pc,
                                address=address, data=data.hex(), origin=origin))

    def sample(self, machine):
        def read(p):
            if 'register' in p:
                value = machine.uc.reg_read(getattr(machine.a, 'UC_ARM_REG_'+p['register']))
                return value.to_bytes(4, 'little').hex()
            return machine.uc.mem_read(p['address'], p['bits']//8).hex()

        while self.next_us <= machine.us:
            group = self.groups.pop(self.next_us)
            reads = [{p['id']: read(p) for p in group} for _ in range(2)]
            self.events.append(dict(kind='sample', tick=machine.time.now, pc=machine.pc,
                                    requestedUs=self.next_us, reads=reads, storesSeen=self.stores))
            self.next_us = min(self.groups, default=machine.plan.duration_ms*1000+1)


def capture(engine, plan, points, out):
    observer = Observer(points)
    control = engine.capture(plan, out, {}, trace_start=True)
    measured = engine.capture(plan, out, {}, observer=observer, trace_start=True)
    return dict(control=control, measured=measured, observations=observer.events)


def _startup(trace, plan, unit):
    # Firmware may manipulate only core registers or SRAM. Require code-hook evidence
    # independent of the requested samples, including in the unobserved control.
    fetches = [e for e in trace if e['kind'] == 'fetch']
    vector = int.from_bytes(bytes(plan.image[FLASH+i] for i in range(4, 8)), 'little')
    require(trace and type(trace[-1]['instructions']) is int and len(fetches) == min(2, trace[-1]['instructions'])
            and fetches and fetches[0]['tick'] == 0
            and fetches[0]['pc'] == vector-1, '缺少从复位入口开始的取指证据')
    for index, event in enumerate(fetches):
        pc, tick = event['pc'], event['tick']
        require(type(pc) is int and not pc % 2 and type(tick) is int and tick//unit == event['atUs']
                and (index == 0 or tick > 0), '启动取指位置或时间异常')
        data = bytes.fromhex(event['data'])
        require(len(data) in (2, 4) and all(plan.image.get(pc+i) == b for i, b in enumerate(data)),
                '启动取指内容与映像不符')


def review(raw, plan, points):
    from .arm_clocks import US
    if plan.f401:
        from .arm_f401_clocks import US
    control, measured = raw['control'], raw['measured']
    for trace in (control, measured):
        _startup(trace, plan, US)
        validate(trace, plan, require_activity=False)
    if control != measured:
        index = next(i for i, (a, b) in enumerate(zip(control, measured)) if a != b)
        raise ValueError(f'事件 {index} 观察引入差异，对照 {control[index]}，观察 {measured[index]}')
    end = control[-1]
    comparison = dict(controlSha256=fingerprint(control), measuredSha256=fingerprint(measured),
                      endUs=end['atUs'], pc=end['pc'], instructions=end['instructions'],
                      deltaUs=0, deltaInstructions=0, gpioEvents=sum(e['kind']=='gpio' for e in control))
    locations = _locations(points)
    times = sorted({p['atUs'] for p in points})
    samples, writes, latest = {}, [], {}
    last = 0
    for index, e in enumerate(raw['observations']):
        tick, pc = e['tick'], e['pc']
        require(type(tick) is int and last <= tick <= end['atUs']*US, '观察时刻倒序或越界')
        require(type(pc) is int and pc%2 == 0 and (pc in plan.image or
                (plan.image.get(pc-2), plan.image.get(pc-1)) == (0x30, 0xbf)), '观察 PC 无效')
        last = tick
        if e['kind'] == 'store':
            address, data = e['address'], bytes.fromhex(e['data'])
            origin = e['origin']
            require((origin == 'instruction' and len(data) in (1, 2, 4, 8)) or
                    (origin == 'exceptionFrame' and len(data) == 32), '写入宽度或来源无效')
            span = range(address, address+len(data))
            require(type(address) is int and SRAM <= address and span.stop <= SRAM+plan.ram_bytes and
                    not locations.isdisjoint(span), '写入不属于观察区间')
            latest.update(enumerate(data, address))
            writes.append((span, origin))
            continue
        require(e['kind'] == 'sample' and times and type(e['requestedUs']) is int
                and e['requestedUs'] == times[0], '缺少或重复采样点')
        requested = times.pop(0)
        require(type(e['storesSeen']) is int and e['storesSeen'] == len(writes), '采样前的写入记录缺失或重复')
        require(0 <= tick-requested*US < US, '采样偏离指定时刻')
        if requested == end['atUs'] and pc != end['pc']:
            raise ValueError(f'终点 PC 不一致，期望 {end["pc"]:#x}，实读 {pc:#x}')
        group = [p for p in points if p['atUs'] == requested]
        reads = e['reads']
        require(len(reads) == 2 and all(set(r) == {p['id'] for p in group} for r in reads),
                '同一时刻两次读数缺失')
        if reads[0] != reads[1]:
            raise ValueError(f'{requested} µs 两次读数不同')
        for p in group:
            name = p['id']
            data = bytes.fromhex(reads[0][name])
            require(len(data) == p.get('bits', 32)//8, f'{name} 采样宽度不符')
            value = int.from_bytes(data, p.get('endian', 'little'))
            row = dict(value=value, bytes=data.hex(), pc=pc, atUs=tick//US, tick=tick, ticksPerUs=US,
                       evidence=f'watch.raw.json#/data/observations/{index}')
            if 'address' in p:
                window = range(p['address'], p['address']+len(data))
                for a, b in zip(window, data):
                    if a in latest and latest[a] != b:
                        raise ValueError(f'{name} 在 {a:#x} 最后写入 {latest[a]:#04x}，实读 {b:#04x}')
                hits = [origin for span, origin in writes if span.start < window.stop and window.start < span.stop]
                row.update(writes=len(hits), frameWrites=hits.count('exceptionFrame'),
                           writtenBytes=sum(a in latest for a in window))
            elif p['register'] == 'PC' and value != pc:
                raise ValueError(f'{name} PC 重读不符，期望 {pc:#x}，实读 {value:#x}')
            samples[name] = row
    require(not times, '观察记录提前结束')
    return samples, [comparison]
