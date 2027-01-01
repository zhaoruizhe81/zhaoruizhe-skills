"""增量 SPI、AB 相和单线边沿。每个时间戳统一更新所有输入。"""

from heapq import merge
from itertools import groupby
from operator import itemgetter


def _inputs(cfg, names, options=()):
    pins = tuple(cfg.get(name) for name in names)
    if (cfg.keys() - {*names, *options, 'type', 'evidence'} or
            not all(isinstance(p, str) and p.strip() for p in pins) or len(set(pins)) != len(pins)):
        raise ValueError(f"{cfg['type']} 需要互异的 {', '.join(names)} 通道且不得有未知字段")
    return pins


def _tag(index, rows):
    for at, level in rows:
        yield at, index, level


class _Lines:
    def __init__(self, pins):
        self.pins = pins
        self.levels = [None] * len(pins)

    def update(self, *args):
        *rows, _, emit = args
        streams = [_tag(i, changes) for i, changes in enumerate(rows) if changes]
        for at, group in groupby(merge(*streams), key=itemgetter(0)):
            old = self.levels.copy()
            for _, index, level in group:
                self.levels[index] = level
            if old != self.levels:
                self.edge(at, old, self.levels, emit)


class Edge:
    def __init__(self, cfg):
        self.pins = _inputs(cfg, ('pin',))
        self.level = None

    def update(self, rows, now, emit):
        for at, level in rows:
            if self.level != level and self.level in ('0', '1') and level in ('0', '1'):
                emit(at, 'edge', level)
            self.level = level

    def pending(self):
        return None

    def proof(self, kind, at):
        return {}


class Quadrature(_Lines):
    # 与 motion.quadrature 相同，A 超前为正。未知或同时反相后不推测漏计数。
    cycle = ('00', '10', '11', '01')

    def __init__(self, cfg):
        super().__init__(_inputs(cfg, ('a', 'b')))
        self.count = 0
        self.baseline = False
        self.seen = set()
        self.continuous = True

    def edge(self, at, old, levels, emit):
        if not all(v in ('0', '1') for v in levels):
            if self.baseline:
                self.baseline = self.continuous = False
                emit(at, 'error', 'AB 相电平未知，计数连续性中断')
            return
        delta = 0
        if self.baseline:
            before, after = ''.join(old), ''.join(levels)
            step = (self.cycle.index(after) - self.cycle.index(before)) % 4
            if step == 2:
                self.continuous = False
                emit(at, 'error', f'AB 非法转换 {before} → {after}')
                return
            delta = 1 if step == 1 else -1
            self.seen.add(self.pins[0] if old[0] != levels[0] else self.pins[1])
            self.count += delta
        self.baseline = True
        emit(at, 'quadrature', dict(count=self.count, delta=delta, continuous=self.continuous))

    def proof(self, kind, at):
        return dict(levels=list(self.levels), mechanicalCalibration=False,
                    **({'missingEdges': sorted(set(self.pins) - self.seen)} if kind == 'incomplete' else {}))

    def pending(self):
        if not self.baseline:
            return 'AB 缺少有效相位对'
        if len(self.seen) < 2:
            return '观察窗内缺少完整双相边沿，方向未验证'


class SPI(_Lines):
    def __init__(self, cfg):
        data = ('mosi', 'miso') if 'miso' in cfg else ('mosi',)
        super().__init__(_inputs(cfg, ('cs', 'sck', *data), ('mode', 'csActive', 'wordBits', 'bitOrder')))
        mode = cfg.get('mode', 0)
        active = cfg.get('csActive', 0)
        self.width = cfg.get('wordBits', 8)
        self.order = cfg.get('bitOrder', 'msb')
        if (type(mode) is not int or mode not in range(4) or type(active) is not int or active not in (0, 1)
                or type(self.width) is not int or not 1 <= self.width <= 32 or self.order not in ('msb', 'lsb')):
            raise ValueError('SPI 需要 mode 0–3、csActive 0/1、wordBits 1–32、bitOrder msb/lsb')
        self.active = str(active)
        self.idle = str(mode >> 1)
        self.trailing = bool(mode & 1)
        self.data = data
        self.selected = None
        self.samples = []
        self.transaction = -1
        self.index = 0

    def _abort(self, at, message, emit):
        emit(at, 'error', message)
        self.selected = None
        self.samples = []

    def edge(self, at, old, levels, emit):
        cs, clock, *bits = levels
        if cs != old[0]:
            if cs == self.active:
                self.transaction += 1
                self.index = 0
                self.selected = at
                if old[0] not in ('0', '1'):
                    self._abort(at, 'SPI 未观察到完整片选起点', emit)
                elif clock != self.idle or clock != old[1]:
                    self._abort(at, 'SPI 片选建立时 SCK 非空闲或同刻变化', emit)
                else:
                    self.words = dict.fromkeys(self.data, 0)
                    emit(at, 'spiSelect', self.transaction)
            elif self.selected is not None:
                if cs not in ('0', '1') or clock != old[1] or clock != self.idle:
                    self._abort(at, 'SPI 片选撤销时电平或时钟不确定', emit)
                elif self.samples or not self.index:
                    self._abort(at, 'SPI 片选中断，字未完成', emit)
                else:
                    emit(at, 'spiDeselect', self.transaction)
                    self.selected = None
            return
        if self.selected is None or old[1] == clock:
            return
        if clock not in ('0', '1'):
            self._abort(at, 'SPI SCK 电平未知', emit)
            return
        if (clock == self.idle) != self.trailing:
            return
        if bits != old[2:] or any(bit not in ('0', '1') for bit in bits):
            self._abort(at, 'SPI 采样沿数据同刻变化或电平未知', emit)
            return
        shift = len(self.samples) if self.order == 'lsb' else self.width - 1 - len(self.samples)
        for name, bit in zip(self.data, bits):
            self.words[name] |= int(bit) << shift
        self.samples.append(at)
        if len(self.samples) == self.width:
            emit(at, 'spi', dict(index=self.index, **self.words))
            self.index += 1
            self.words = dict.fromkeys(self.data, 0)
            self.samples = []

    def proof(self, kind, at):
        info = dict(transaction=self.transaction, startPs=self.selected, samplesPs=self.samples.copy())
        if self.samples:
            info['startPs'] = self.samples[0]
        if kind in ('error', 'incomplete'):
            info.update(errorBit=len(self.samples), wordIndex=self.index)
        return info

    def pending(self):
        if self.selected is not None:
            return 'SPI 片选尚未撤销'
