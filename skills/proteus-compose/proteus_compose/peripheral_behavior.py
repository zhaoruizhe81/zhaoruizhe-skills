"""Backend-independent factories, matrix logic and timed register behavior."""
import operator
import re
from dataclasses import dataclass, field
from functools import reduce

from .validation import choice, fields, integer


class Behaviors:
    """One registry per interface. Only application code can supply factories."""

    def __init__(self):
        self._factories = {}

    def register(self, name):
        def install(factory):
            if not isinstance(name, str) or not name.strip() or not callable(factory):
                raise ValueError('外设模型需要非空名称和工厂')
            if name in self._factories:
                raise ValueError(f'外设模型重复注册 {name}')
            self._factories[name] = factory
            return factory
        return install

    def names(self):
        return tuple(self._factories)

    def create(self, name, path, *args, **kwargs):
        choice(name, path, self._factories)
        return self._factories[name](*args, **kwargs)


def matrix_low_columns(row_levels, contacts, columns, *, ops=operator):
    """One row mask per column. Lower the same logic to integers or simulator expressions."""
    terms = (ops.mul(ops.ne(ops.and_(row_levels, mask), mask), column)
             for mask, column in zip(contacts, columns, strict=True))
    return reduce(ops.or_, terms)


_STATE = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}')
_MAX_US = 60_000_000


def state_name(value, path):
    if not isinstance(value, str) or not _STATE.fullmatch(value):
        raise ValueError(path + ': 无效状态名')


def _check_value(value, path, size, has_input):
    if not isinstance(value, dict):
        integer(value, 0, 255, path)
        return
    fields(value, path, ('source',), ('andMask', 'xorMask', 'add'))
    if value['source'] != 'input' or not has_input:
        integer(value['source'], 0, size - 1, path + '/source')
    for key in ('andMask', 'xorMask', 'add'):
        if key in value:
            integer(value[key], -255 if key == 'add' else 0, 255, path + '/' + key)


def _value(value, bank, byte):
    if isinstance(value, int):
        return value
    source = value['source']
    raw = byte if source == 'input' else bank[source]
    masked = (raw & value.get('andMask', 255)) ^ value.get('xorMask', 0)
    return (masked + value.get('add', 0)) & 255


def _check_actions(rule, path, size, spi):
    event = rule['on']
    has_input = event in ('address', 'select', 'write', 'read')
    if 'reply' in rule:
        if event != 'read' and not (spi and event == 'begin'):
            raise ValueError(path + '/reply: 仅用于 read 或 SPI begin')
        _check_value(rule['reply'], path + '/reply', size, has_input)
    if 'nack' in rule and (event != 'address' or rule['nack'] is not True):
        raise ValueError(path + '/nack: 仅 I²C address 接受 true')
    if 'set' in rule:
        changes = rule['set']
        if not isinstance(changes, list) or not 1 <= len(changes) <= size:
            raise ValueError(path + '/set: 需要非空寄存器更新数组')
        seen = set()
        for i, change in enumerate(changes):
            where = f'{path}/set/{i}'
            fields(change, where, ('register', 'value'))
            reg = change['register']
            integer(reg, 0, size - 1, where + '/register')
            if reg in seen:
                raise ValueError(where + '/register: 同一转换重复更新')
            seen.add(reg)
            _check_value(change['value'], where + '/value', size, has_input)
    if not {'to', 'set', 'reply', 'nack'}.intersection(rule):
        raise ValueError(path + ': 缺少状态转换或动作')


def _check_rule(rule, path, states, size, spi):
    fields(rule, path, ('from', 'on'), ('to', 'afterUs', 'beforeUs', 'register', 'value', 'mask',
                                       'reply', 'set', 'nack'))
    choice(rule['from'], path + '/from', states)
    events = ('begin', 'select', 'write', 'read', 'end', 'timeout')
    event = rule['on']
    choice(event, path + '/on', events if spi else (*events, 'address'))
    if 'to' in rule:
        choice(rule['to'], path + '/to', states)
    if event == 'timeout' and ('to' not in rule or 'beforeUs' in rule or 'afterUs' not in rule):
        raise ValueError(path + ': timeout 须指定 to 和 afterUs，不接受 beforeUs')
    lower = rule.get('afterUs', 0)
    integer(lower, int(event == 'timeout'), _MAX_US, path + '/afterUs')
    if 'beforeUs' in rule:
        integer(rule['beforeUs'], lower + 1, _MAX_US, path + '/beforeUs')
    if 'register' in rule:
        if event not in ('select', 'write', 'read'):
            raise ValueError(path + '/register: 仅用于选址、写入或读取')
        integer(rule['register'], 0, size - 1, path + '/register')
    if 'value' in rule or 'mask' in rule:
        if event not in ('address', 'select', 'write', 'read'):
            raise ValueError(path + '/value: 该事件没有输入字节')
        mask = rule.get('mask', 255)
        integer(mask, 1, 255, path + '/mask')
        integer(rule.get('value'), 0, 255, path + '/value')
        if rule['value'] & ~mask:
            raise ValueError(path + '/value: 目标值包含 mask 之外的位')
    _check_actions(rule, path, size, spi)


@dataclass
class Decision:
    """An uncommitted byte response. Discarding a prefetch also discards its timers."""

    state: str
    entered: int
    bank: bytearray
    steps: list = field(default_factory=list)
    reply: int | None = None
    nack: bool = False

    def apply(self, index, rule, us, byte, register=None):
        if 'reply' in rule:
            self.reply = _value(rule['reply'], self.bank, byte)
        self.nack = rule.get('nack', False)
        # Parallel assignments read the same pre-transition bank.
        changes = [(c['register'], _value(c['value'], self.bank, byte)) for c in rule.get('set', ())]
        if rule['on'] == 'write':
            self.bank[register] = byte
        for target, value in changes:
            self.bank[target] = value
        if 'to' in rule:
            self.state, self.entered = rule['to'], us
        self.steps.append((index, us))


class StateMachine:
    """Bounded, ordered byte rules. Only timeouts can run without an external event."""

    def __init__(self, config, path, *, size, spi):
        fields(config, path, ('initial', 'states', 'transitions'))
        states = config['states']
        if not isinstance(states, list) or not 1 <= len(states) <= 64:
            raise ValueError(path + '/states: 需要 1 到 64 个状态')
        for i, name in enumerate(states):
            state_name(name, f'{path}/states/{i}')
        if len(set(states)) != len(states):
            raise ValueError(path + '/states: 状态名重复')
        choice(config['initial'], path + '/initial', states)
        self.state, self.entered = config['initial'], 0
        self.rules, self.timers = {}, {}
        rules = config['transitions']
        if not isinstance(rules, list) or not 1 <= len(rules) <= 512:
            raise ValueError(path + '/transitions: 需要 1 到 512 条转换')
        for i, rule in enumerate(rules):
            where = f'{path}/transitions/{i}'
            _check_rule(rule, where, states, size, spi)
            source, event = rule['from'], rule['on']
            if event != 'timeout':
                self.rules.setdefault((source, event), []).append((i, rule))
                continue
            if source in self.timers:
                raise ValueError(where + ': 同一状态只允许一个 timeout')
            self.timers[source] = (i, rule)
            target = rule['to']
            while target in self.timers:
                if target == source:
                    raise ValueError(where + ': timeout 链成环')
                target = self.timers[target][1]['to']

    def advance(self, us, bank):
        trial = Decision(self.state, self.entered, bank.copy())
        while trial.state in self.timers:
            index, rule = self.timers[trial.state]
            deadline = trial.entered + rule['afterUs']
            if deadline > us:
                break
            trial.apply(index, rule, deadline, None)
        return trial

    def preview(self, event, us, bank, register=None, byte=None):
        trial = self.advance(us, bank)
        age = us - trial.entered
        if event == 'read':
            byte = trial.reply = trial.bank[register]
        for index, rule in self.rules.get((trial.state, event), ()):
            if age < rule.get('afterUs', 0) or ('beforeUs' in rule and age >= rule['beforeUs']):
                continue
            if 'register' in rule and rule['register'] != register:
                continue
            if 'value' in rule and byte & rule.get('mask', 255) != rule['value']:
                continue
            trial.apply(index, rule, us, byte, register)
            break
        else:
            if event == 'write':
                trial.bank[register] = byte
        return trial

    def commit(self, trial, bank, record):
        self.state, self.entered = trial.state, trial.entered
        bank[:] = trial.bank
        record['stateAfter'] = self.state
        for index, at in trial.steps:
            record['transitions'].append(index)
            record['transitionUs'].append(at)
