"""增量解码累计数字通道。时间和采样点均为绝对整数皮秒。"""

from bisect import bisect_left, bisect_right
from itertools import chain
from operator import itemgetter
from pathlib import Path

from .decode_edges import Edge, Quadrature, SPI
from .decoder_utils import load_font as _font, merge_changes as _changes

_SECOND = 10**12
_FONT = Path(__file__).resolve().parent / "resources/font.h"
_BINARY = ("0", "1")


def _integer(value, key, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{key} 须为 {low}–{high} 的整数")
    return value


def _name(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("解码器名与通道名须为非空字符串")
    return value


class _UART:
    def __init__(self, cfg):
        self.pins = (_name(cfg.get("pin")),)
        baud = _integer(cfg.get("baud"), "baud", 1, _SECOND // 4)
        self.bits = _integer(cfg.get("dataBits", 8), "dataBits", 5, 9)
        self.parity = cfg.get("parity", "none")
        if self.parity not in ("none", "even", "odd", "mark", "space"):
            raise ValueError("parity 须为 none/even/odd/mark/space")
        stops = cfg.get("stopBits", 1)
        if type(stops) not in (int, float) or stops not in (1, 1.5, 2):
            raise ValueError("stopBits 须为 1、1.5 或 2")
        # 用四分之一位表示中心点，从起始沿独立换算，避免逐位舍入累积。
        self.stop = 1 + self.bits + (self.parity != "none")
        centers = [4 * i + 2 for i in range(self.stop + 1)]
        if stops > 1:
            centers.append(4 * self.stop + (5 if stops == 1.5 else 6))
        self.offsets = [q * _SECOND // (4 * baud) for q in centers]
        self.level = self.start = None
        self.ignore_until = -1

    def _sample(self, until, emit):
        while self.start is not None:
            i = self.index
            at = self.start + self.offsets[i]
            if at > until:
                break
            if self.level not in _BINARY:
                issue = "UART 采样电平未知"
            elif i == 0:
                issue = "UART 起始位错误" if self.level != "0" else None
            elif i <= self.bits:
                self.value |= int(self.level) << (i - 1)
                issue = None
            elif i < self.stop:
                odd = self.value.bit_count() & 1
                expected = {"even": odd, "odd": 1 - odd, "mark": 1, "space": 0}
                issue = (
                    "UART 校验位错误"
                    if int(self.level) != expected[self.parity]
                    else None
                )
            else:
                issue = "UART 停止位错误" if self.level != "1" else None
            if issue:
                emit(at, "error", issue)
                # 帧内错误后跳过剩余位，防止把帧内下降沿识别成新帧。
                self.ignore_until = self.start + self.offsets[-1] if i else at
                self.start = None
            elif i == len(self.offsets) - 1:
                emit(at, "uart", chr(self.value))
                self.start = None
            else:
                self.index += 1

    def update(self, rows, now, emit):
        for at, level in rows:
            self._sample(at - 1, emit)
            if (
                self.start is None
                and at > self.ignore_until
                and self.level == "1"
                and level == "0"
            ):
                self.start = at
                self.index = self.value = 0
            self.level = level
        self._sample(now, emit)

    def pending(self):
        if self.start is not None:
            return "UART 帧尚未采样完毕"

    def proof(self, kind, at):
        info = dict(startPs=self.start, samplesPs=[self.start + t for t in self.offsets if self.start + t <= at])
        if kind == 'uart':
            info['byte'] = self.value
        else:
            info['errorBit'] = self.index
        return info


class _PWM:
    def __init__(self, cfg):
        self.pins = (_name(cfg.get("pin")),)
        self.level = self.rise = self.fall = None

    def update(self, rows, now, emit):
        for at, level in rows:
            if level not in _BINARY:
                if self.level in _BINARY:
                    emit(at, "error", "PWM 电平未知")
                self.rise = self.fall = None
            elif self.level == "0" and level == "1":
                if self.fall is not None:
                    period = at - self.rise
                    emit(
                        at,
                        "pwm",
                        {
                            "frequencyHz": _SECOND / period,
                            "dutyPercent": 100 * (self.fall - self.rise) / period,
                        },
                    )
                self.rise, self.fall = at, None
            elif self.level == "1" and level == "0" and self.rise is not None:
                self.fall = at
            self.level = level

    def pending(self):
        if self.rise is not None:
            return "PWM 末周期未闭合"

    def proof(self, kind, at):
        return dict(startPs=self.rise if self.rise is not None else at, fallPs=self.fall)


def _glyphs(font):
    if font is None:
        return _font(_FONT)
    if not isinstance(font, dict) or not font:
        raise ValueError("font 须为字符到等宽列字节数组的映射")
    glyphs = {}
    width = None
    for char, columns in font.items():
        if (
            not isinstance(char, str)
            or len(char) != 1
            or not isinstance(columns, list)
            or not columns
            or (width and len(columns) != width)
        ):
            raise ValueError("font 需要单字符和等宽非空字模")
        width = len(columns)
        glyph = bytes(_integer(x, "font", 0, 255) for x in columns)
        if glyph in glyphs:
            raise ValueError("font 字模重复")
        glyphs[glyph] = char
    glyphs.setdefault(bytes(width), " ")
    return glyphs


# 参数也可能落在页、列命令的编码范围，必须先按命令长度消费。
_ARGS = {
    0x20: 1,
    0x21: 2,
    0x22: 2,
    0x26: 6,
    0x27: 6,
    0x29: 5,
    0x2A: 5,
    0x81: 1,
    0x8D: 1,
    0xA3: 2,
    0xA8: 1,
    0xAD: 1,
    0xD3: 1,
    0xD5: 1,
    0xD6: 1,
    0xD9: 1,
    0xDA: 1,
    0xDB: 1,
}


class _OLED:
    def __init__(self, cfg):
        self.address = _integer(cfg.get("address", 60), "address", 0, 127)
        self.width = _integer(cfg.get("width", 128), "width", 1, 256)
        self.offset = _integer(
            cfg.get("columnOffset", 0), "columnOffset", 0, 256 - self.width
        )
        height = _integer(cfg.get("height", 64), "height", 8, 64)
        if height % 8:
            raise ValueError("height 须为 8 的倍数")
        self.glyphs = _glyphs(cfg.get("font"))
        self.size = len(next(iter(self.glyphs)))
        spacing = 1 if cfg.get("font") is None else 0
        self.step = self.size + _integer(cfg.get("spacing", spacing), "spacing", 0, 255)
        self.rows = [[None] * self.width for _ in range(height // 8)]
        self.columns = (0, self.width + self.offset - 1)
        self.pages = (0, len(self.rows) - 1)
        self.mode = 2
        self.x = self.page = 0
        self.command = None
        self.selected = False
        self.dirty = {}

    def _command(self, byte):
        if self.command is not None:
            cmd = self.command
            self.args.append(byte)
            if len(self.args) < _ARGS[cmd]:
                return
            self.command = None
            if cmd == 0x20:
                if byte > 2:
                    raise ValueError("OLED 寻址模式错误")
                self.mode = byte
            elif cmd in (0x21, 0x22):
                lo, hi = self.args
                if lo > hi or hi >= (
                    self.width + self.offset if cmd == 0x21 else len(self.rows)
                ):
                    raise ValueError("OLED 寻址范围错误")
                if cmd == 0x21:
                    self.columns, self.x = (lo, hi), lo
                else:
                    self.pages, self.page = (lo, hi), lo
        elif byte in _ARGS:
            self.command, self.args = byte, []
        elif 0xB0 <= byte <= 0xB7:
            self.page = byte - 0xB0
        elif byte < 0x10:
            self.x = (self.x & 0xF0) | byte
        elif byte < 0x20:
            self.x = (self.x & 15) | ((byte & 15) << 4)

    def _advance(self):
        if self.mode == 2:
            self.x = (self.x + 1) % (self.width + self.offset)
        elif self.mode == 1:
            self.page += 1
            if self.page > self.pages[1]:
                self.page = self.pages[0]
                self.x = self.columns[0] if self.x >= self.columns[1] else self.x + 1
        else:
            self.x += 1
            if self.x > self.columns[1]:
                self.x = self.columns[0]
                self.page = (
                    self.pages[0] if self.page >= self.pages[1] else self.page + 1
                )

    def receive(self, at, value, emit):
        if value["index"] == -1:
            self.selected = value["address"] == self.address and not value["read"]
            self.control = None
            self.more = False
        if not self.selected:
            return
        if not value["ack"]:
            raise ValueError("OLED 写入 NACK")
        if value["index"] == -1:
            return
        byte = value["byte"]
        if self.control is None:
            if byte & 0x3F:
                raise ValueError("OLED 控制字错误")
            self.control = byte
            self.more = True
            return
        if self.control & 0x40:
            if self.command is not None:
                raise ValueError("OLED 命令参数缺失")
            x = self.x - self.offset
            if self.page >= len(self.rows) or x >= self.width:
                raise ValueError("OLED 写入超出范围")
            if x >= 0:
                self.rows[self.page][x] = byte
                self.dirty[self.page] = None
                emit(at, "pixel", {"x": x, "page": self.page, "byte": byte})
            self._advance()
        else:
            self._command(byte)
        if self.control & 0x80:
            self.control = None
        self.more = self.control is None

    def _text(self, row):
        chars = []
        end = max(i for i, value in enumerate(row) if value is not None) + 1
        for x in range(0, min(end, self.width - self.size + 1), self.step):
            glyph = row[x : x + self.size]
            gap = row[x + self.size : x + self.step]
            if None in glyph or any(gap):
                chars.append("?")
            else:
                chars.append(self.glyphs.get(bytes(glyph), "?"))
        return "".join(chars).rstrip(" ")

    def finish(self, at, emit):
        if self.selected and self.more:
            raise ValueError("OLED 控制序列中断")
        for page in self.dirty:
            emit(at, "oled", self._text(self.rows[page]), row=page)
        self.dirty.clear()
        self.selected = False

    def abort(self):
        self.selected = False
        self.command = None
        self.dirty.clear()


class _Bus:
    def __init__(self, cfg):
        self.pins = (_name(cfg.get("scl")), _name(cfg.get("sda")))
        if self.pins[0] == self.pins[1]:
            raise ValueError("scl 与 sda 须为不同通道")
        self.display = _OLED(cfg) if cfg["type"] == "oled" else None
        self.clock = self.data = None
        self.active = self.idle_high = False
        self.bits = ""
        self.transaction = self.segment = -1
        self.begin = self.low = None
        self.samples, self.durations = [], []
        self.ack_rise = None

    def proof(self, kind, at):
        info = dict(transaction=self.transaction, segment=self.segment,
                    startPs=self.begin if self.begin is not None else at)
        if kind in ('i2c', 'pixel', 'error', 'incomplete'):
            if self.samples:
                info.update(startPs=self.samples[0], samplesPs=self.samples, sclLowPs=self.durations)
            if kind in ('i2c', 'pixel'):
                info['ackBy'] = 'controller' if self.read and self.index > 0 else 'target'
            else:
                info.update(errorBit=min(8, len(self.samples)), byteIndex=self.index)
                if self.ack_rise is not None:
                    # SCL 高段直接遇 STOP/Sr，第九次上升可能只是边界建立沿。
                    info.update(errorBit=8, byteIndex=self.index - 1, unclosedAckPs=self.ack_rise)
        return info

    def _boundary(self, at, start, emit):
        repeated = self.active
        if start:
            self.transaction += int(not repeated)
            self.segment = self.segment + 1 if repeated else 0
            self.begin = at
        if self.evidence and not self.display:
            kind = ('restart' if repeated else 'start') if start else 'stop'
            emit(at, kind, {'transaction': self.transaction, 'segment': self.segment})
        self.active = start
        self.index, self.bits = -1, ''
        self.ack_rise = None
        self.samples, self.durations = [], []

    def _bit(self, at, data, emit):
        if self.evidence:
            self.samples.append(at)
            self.durations.append(at - self.low)
        if len(self.bits) < 8:
            self.bits += data
            return
        byte = int(self.bits, 2)
        self.bits = ""
        if self.index == -1:
            self.address, self.read = byte >> 1, bool(byte & 1)
        value = {
            "address": self.address,
            "read": self.read,
            "index": self.index,
            "byte": byte,
            "ack": data == "0",
        }
        self.index += 1
        self.ack_rise = at
        if self.display:
            self.display.receive(at, value, emit)
        else:
            emit(at, "i2c", value)
        self.samples, self.durations = [], []

    def _edge(self, at, clock, data, new_clock, new_data, emit):
        high = clock == new_clock == "1"
        start = high and new_data == "0" and (data == "1" or self.idle_high)
        stop = high and data == "0" and new_data == "1"
        if start or stop:
            if self.active:
                # STOP 或重复 START 的 SCL 拉高会留下一个额外采样点。
                if self.index < 0 or self.bits != data:
                    raise ValueError("I²C 字节不完整或缺少第九拍")
                if self.display:
                    self.display.finish(at, emit)
            if self.active or start:
                self._boundary(at, start, emit)
        elif self.active:
            if new_clock not in _BINARY or (
                new_clock == "1" and new_data not in _BINARY
            ):
                raise ValueError("I²C 电平未知")
            if clock == '1' and new_clock == '0':
                self.low = at
                self.ack_rise = None
            if clock == "0" and new_clock == "1":
                if data != new_data:
                    raise ValueError("SCL 上升沿与 SDA 变化同刻")
                self._bit(at, new_data, emit)

    def update(self, scl, sda, now, emit):
        # 上一批的末态只作为基线，同一皮秒的双线变化仍由 _changes 合并。
        for at, clock, data, nc, nd in _changes(
            chain([(-1, self.clock)], scl), chain([(-1, self.data)], sda)
        ):
            if at < 0:
                continue
            try:
                self._edge(at, clock, data, nc, nd, emit)
            except ValueError as exc:
                emit(at, "error", str(exc))
                if self.display:
                    self.display.abort()
                self.active = False
                self.index, self.bits = -1, ''
                self.samples, self.durations = [], []
                if clock == nc == '1' and data == '1' and nd == '0':
                    self._boundary(at, True, emit)
            self.clock, self.data = nc, nd
            self.idle_high = (
                not self.active
                and nc == "1"
                and (nd == "1" or (self.idle_high and nd == "x"))
            )

    def pending(self):
        if self.active:
            return "I²C 事务尚未结束"
        if self.display and self.display.command is not None:
            return "OLED 命令尚缺参数"


class Decoder:
    """传入 decoders 名称映射。每次仅消费上次水位之后、now_ps 及以前的边沿。"""

    def __init__(self, config: dict, *, evidence=False):
        if not isinstance(config, dict):
            raise ValueError("decoders 须为名称映射")  # noqa: TRY004 - CLI input validation
        self.config = config
        self.sources = {}
        self.positions = {}
        self.now = -1
        self.closed = False
        types = {"uart": _UART, "pwm": _PWM, "i2c": _Bus, "oled": _Bus,
                 "spi": SPI, "quadrature": Quadrature, "edge": Edge}
        for name, cfg in config.items():
            if not isinstance(cfg, dict) or cfg.get("type") not in tuple(types):
                raise ValueError(f"{name} 解码器类型错误")
            source = types[cfg["type"]](cfg)
            if type(cfg.get('evidence', False)) is not bool:
                raise ValueError('evidence 须为布尔值')
            source.evidence = evidence or cfg.get('evidence', False)
            self.sources[_name(name)] = source
            for pin in source.pins:
                self.positions[pin] = 0

    def update(self, channels, now_ps: int, final=False) -> list[dict]:
        if type(now_ps) is not int or now_ps < 0 or now_ps < self.now:
            raise ValueError("now_ps 须为非负且不倒退的整数")
        if self.closed:
            if now_ps == self.now:
                return []
            raise ValueError("解码已结束")
        new = {}
        for pin, begin in self.positions.items():
            rows = channels.get(pin, [])
            if len(rows) < begin:
                raise ValueError(f"{pin} 累计列缩短")
            end, last = begin, self.now
            while end < len(rows) and rows[end][0] <= now_ps:
                at, level = rows[end]
                if (
                    type(at) is not int
                    or at <= last
                    or level not in ("0", "1", "x", "z")
                ):
                    raise ValueError(f"{pin} 时间或电平错误 @ {at} ps")
                last = at
                end += 1
            new[pin] = rows[begin:end]

        events = []

        def emit(ps, kind, value, **extra):
            event = dict(ps=ps, source=name, kind=kind, value=value, **extra)
            if source.evidence:
                event.update(source.proof(kind, ps))
                start = event.setdefault('startPs', ps)
                event.update(endPs=ps, edgeRanges={})
                for pin in source.pins:
                    # 只在已确认的前缀中二分。保留起点前的基线，以便复算稳定电平。
                    rows = channels.get(pin, [])
                    limit = self.positions[pin] + len(new[pin])
                    left = bisect_left(rows, start, hi=limit, key=itemgetter(0))
                    right = bisect_right(rows, ps, hi=limit, key=itemgetter(0))
                    event['edgeRanges'][pin] = [max(0, left - 1), right]
            events.append(event)

        for name, source in self.sources.items():
            source.update(*(new[pin] for pin in source.pins), now_ps, emit)
        if final:
            for name, source in self.sources.items():
                pending = source.pending()
                if pending:
                    emit(now_ps, 'incomplete', pending)
            self.closed = True
        for pin, rows in new.items():
            self.positions[pin] += len(rows)
        self.now = now_ps
        events.sort(key=lambda e: e["ps"])
        return events
