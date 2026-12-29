"""在原始数据上检查列声明。解析值仅用于比较，不回写 CSV、rows 或模型。"""

import math
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from .model import _column_type


class RegionalValue(ValueError):
    """需要由 Power Query 按区域设置解释的值。"""


def is_blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _number(text, kind):
    if not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', text):
        if re.fullmatch(r'[+-]?(?:[0-9]{1,3}(?:[, .][0-9]{3})+|[0-9]+),[0-9]+|'
                        r'[+-]?[0-9]{1,3}(?:[, ][0-9]{3})+(?:\.[0-9]+)?', text):
            raise RegionalValue
        raise ValueError('需为有限数值')
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError('数值超出解析范围') from None
    if kind == 'int64':
        if not -(2**63) <= value < 2**63:
            raise ValueError('整数越界')
        if value != value.to_integral_value():
            raise ValueError('整数含小数部分')
    elif kind == 'decimal':
        if not Decimal('-922337203685477.5808') <= value <= Decimal('922337203685477.5807'):
            raise ValueError('固定小数越界')
        if value != value.quantize(Decimal('0.0001')):
            raise ValueError('固定小数超过四位小数')
    else:
        number = float(value)
        if not math.isfinite(number) or (value and not number):
            raise ValueError('数值超出 double 范围')
    return value


def _date(text, kind):
    regional = re.fullmatch(r'([0-9]{1,2})[./-]([0-9]{1,2})[./-]([0-9]{4})', text)
    if regional:
        a, b, year = map(int, regional.groups())
        for month, day in ((a, b), (b, a)):
            try:
                datetime(year, month, day)
            except ValueError:
                continue
            raise RegionalValue
        raise ValueError('无效日期')
    parts = re.fullmatch(r'([0-9]{4})([-/])([0-9]{1,2})\2([0-9]{1,2})'
                         r'([ T][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?)?', text)
    if parts:
        year, _, month, day, time = parts.groups()
        if not time or kind == 'dateTime':
            # 统一小数秒位数，避免 Python 3.10 与较新版本解析结果不同。
            if time and '.' in time:
                clock, fraction = time.split('.')
                time = f'{clock}.{fraction:0<6}'
            try:
                return datetime.fromisoformat(f'{year}-{month:0>2}-{day:0>2}{time or ""}')
            except ValueError:
                pass
    raise ValueError('无效日期或时间，请用 YYYY-MM-DD，datetime 可附 HH:MM:SS')


def parse_value(value, kind):
    if not isinstance(value, (str, int, float)) or (isinstance(value, float) and not math.isfinite(value)):
        raise ValueError('需为有限标量')
    if kind == 'string':
        return str(value).rstrip().casefold()
    text = str(value).strip()
    if kind == 'boolean':
        if text.lower() not in ('true', 'false'):
            raise ValueError('只接受 true 或 false')
        return text.lower() == 'true'
    if kind == 'dateTime' or kind == 'date':
        return _date(text, kind)
    return _number(text, kind)


class _Samples:
    def __init__(self):
        self.count = 0
        self.items = []

    def add(self, message):
        self.count += 1
        if len(self.items) < 5:
            self.items.append(message)

    def report(self, dest, table):
        dest.extend(self.items)
        if self.count > len(self.items):
            dest.append(f'{table} 共 {self.count} 项数据问题，仅显示前 {len(self.items)} 项')


def _period(value, unit):
    if isinstance(value, Decimal):
        return int(value)
    if unit == 'day':
        return value.toordinal()
    if unit == 'month':
        return value.year * 12 + value.month - 1
    if unit == 'quarter':
        return value.year * 4 + (value.month - 1) // 3
    return value.year


class _Column:
    def __init__(self, table, column):
        self.name = column['name']
        self.ref = f'{table}[{self.name}]'
        self.declared = column.get('type', 'text')
        self.kind = _column_type(column)
        if self.declared.lower() == 'date':
            self.kind = 'date'
        for option in ('required', 'unique'):
            if not isinstance(column.get(option, False), bool):
                raise ValueError(f'{self.ref} 的 {option} 必须是布尔值')
        self.required = column.get('isKey') or column.get('required')
        self.seen = {} if column.get('isKey') or column.get('unique') else None
        self.bounds = {}
        for side in ('min', 'max'):
            if side in column:
                if self.kind in ('string', 'boolean'):
                    raise ValueError(f'{self.ref} 的 {side} 仅用于数值、日期或时间')
                try:
                    self.bounds[side] = parse_value(column[side], self.kind)
                except ValueError:
                    raise ValueError(f'{self.ref} 的 {side} 需要明确的 {self.declared} 值') from None
        if len(self.bounds) == 2 and self.bounds['min'] > self.bounds['max']:
            raise ValueError(f'{self.ref} 的 min 大于 max')
        self.unit = column.get('period')
        if 'period' in column:
            dates = ('day', 'month', 'quarter', 'year')
            units = {'date': dates, 'dateTime': dates, 'int64': ('integer', 'year')}
            if self.unit not in units.get(self.kind, ()):
                raise ValueError(f'{self.ref} 的 period 与类型不匹配或无效')
        self.periods = set()
        self.incomplete = False
        self.nulls = self.empty = 0

    def check(self, raw, where, errors, warnings):
        if is_blank(raw):
            if raw is None:
                self.nulls += 1
            else:
                self.empty += 1
            if self.required:
                reason = '空值 null' if raw is None else '空值（空字符串或空白）'
                errors.add(f'{self.ref} {where} 不允许{reason}')
            return
        try:
            value = parse_value(raw, self.kind)
        except RegionalValue:
            self.incomplete = True
            warnings.add(f'{self.ref} {where} {raw!r:.80} 需按区域格式在 Desktop 刷新确认，相关约束待验')
            return
        except ValueError as exc:
            self.incomplete = True
            errors.add(f'{self.ref} {where} 期望 {self.declared}，实际 {raw!r:.80}，{exc}')
            return
        if self.seen is not None:
            first = self.seen.setdefault(value, where)
            if first != where:
                errors.add(f'{self.ref} {where} 存在重复键值 {raw!r:.80}，首次在 {first}')
        for side, limit in self.bounds.items():
            if (side == 'min' and value < limit) or (side == 'max' and value > limit):
                errors.add(f'{self.ref} {where} {raw!r:.80} 超出范围 {side}={limit}')
        if self.unit:
            self.periods.add(_period(value, self.unit))

    def finish(self, count, errors, warnings):
        if self.nulls + self.empty == count:
            warnings.add(f'{self.ref} 全空列（空值 {self.nulls}，空字符串或空白 {self.empty}）')
        if self.periods and not self.incomplete:
            missing = max(self.periods) - min(self.periods) + 1 - len(self.periods)
            if missing:
                errors.add(f'{self.ref} 期间不连续，首末期间之间缺少 {missing} 个期间（{self.unit}）')


def check_data(table, records, errors, warnings):
    name = table['name']
    columns = [_Column(name, col) for col in table.get('columns', [])]
    if records is None:
        return  # 自定义 M 仅检查声明。
    bad, risks = _Samples(), _Samples()
    count = 0
    for where, row in records:
        count += 1
        for col in columns:
            col.check(row.get(col.name), where, bad, risks)
    if count:
        for col in columns:
            col.finish(count, bad, risks)
    else:
        risks.add(f'{name} 空表，没有数据行')
    bad.report(errors, name)
    risks.report(warnings, name)
