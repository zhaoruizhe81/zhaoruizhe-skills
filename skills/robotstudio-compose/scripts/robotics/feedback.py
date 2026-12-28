"""One control scan at a time, with external input records and a deterministic replay."""

import json
import math
import os
import queue
import select
import sys
import threading
import time
from contextlib import closing
from copy import deepcopy
from pathlib import Path

from planning import load, require, unique

from . import controller, machine
from .project import encode, put, sha
from .sensors import Bank


class Session:
    """Stateful soft controller. Each call consumes just the current input image."""

    def __init__(self, assembly, resolved):
        self.dt = resolved['dt']
        self.outputs = sorted(set(resolved['signals']) - resolved.get('inputs', {}).keys())
        self._bank = Bank(assembly, resolved)
        self._cycles = controller.cycles(assembly, resolved, bank=self._bank)
        self._state = next(self._cycles)
        self.trace = None
        self.tick = 0

    @classmethod
    def open(cls, plan):
        path = Path(plan)
        return cls(*machine.resolve(load(path), path.parent)[:2])

    @property
    def state(self):
        return deepcopy(self._state)

    def step(self, samples=None, *, stop=None, read_at=None):
        require(self.trace is None, '控制已结束，禁止继续写入')
        self._bank.read_at = read_at
        try:
            if stop is not None:
                self._cycles.throw(ValueError(stop))
            self._state = self._cycles.send(deepcopy(samples))
        except StopIteration as done:
            self.trace = done.value
            self._state = self.trace['frames'][-1]
        halted = self.trace is not None and not self.trace['ok']
        row = self._state
        reply = dict(
            tick=self.tick,
            t=row['t'],
            q=row['q'][:],
            outputs={k: False if halted else row['signals'][k] for k in self.outputs},
            done=self.trace is not None,
            stopped=halted,
        )
        if halted:
            reply['failure'] = deepcopy(self.trace['first_unmet'])
        self.tick += 1
        return reply


def _schedule(rows):
    require(isinstance(rows, list) and len(rows) <= 100001, '输入回放须为周期数组')
    by_tick = {}
    previous = -1
    for row in rows:
        require(isinstance(row, dict) and set(row) == {'tick', 'samples'}, '输入行需 tick 和 samples')
        i = row['tick']
        require(
            type(i) is int and previous < i <= 100000 and isinstance(row['samples'], list),
            '输入周期须非负且严格递增，samples 须为数组',
        )
        by_tick[i] = row['samples']
        previous = i
    return by_tick


class _Stream:
    """Bounded reader independent of the controller clock, including Windows pipes."""

    def __init__(self):
        self.lines = queue.Queue(maxsize=2)
        fd = sys.stdin.fileno()

        def reader():
            buffer = b''
            try:
                while True:
                    chunk = os.read(fd, 4096)
                    if not chunk:
                        break
                    buffer += chunk
                    while b'\n' in buffer:
                        line, buffer = buffer.split(b'\n', 1)
                        if len(line) > 65536:
                            raise ValueError
                        self.lines.put(line)
                    if len(buffer) > 65536:
                        raise ValueError
            except (ValueError, OSError):
                self.lines.put(b'')
            finally:
                self.lines.put(None)

        threading.Thread(target=reader, daemon=True).start()

    def read(self, session, timeout):
        print(encode(dict(type='sample', tick=session.tick, state=session.state)).decode(), flush=True)
        try:
            line = self.lines.get(timeout=max(0, timeout))
        except queue.Empty:
            return [], '输入等待超时'
        if line is None:
            return [], '输入流提前关闭'
        try:
            packet = _schedule([json.loads(line, object_pairs_hook=unique)])
            encode(packet)
            return packet[session.tick], None
        except (KeyError, ValueError, TypeError, RecursionError):
            return [], '输入行格式错误或周期不符'


def _load(plan):
    blob = plan.read_bytes()
    a, p, _ = machine.resolve(json.loads(blob, object_pairs_hook=unique), plan.parent)
    require(p.get('inputs'), '在线控制需要至少一个输入')
    return a, p, sha(blob)


def _pace(due):
    while (ahead := due - time.monotonic()) > 0:
        if sys.platform != 'darwin':
            time.sleep(ahead)
            continue
        # Darwin merges background timers. NOTE_CRITICAL | NOTE_USECONDS keeps this
        # one-shot local to the control clock without spinning or changing process priority.
        with closing(select.kqueue()) as port:
            event = select.kevent(
                1,
                filter=select.KQ_FILTER_TIMER,
                flags=select.KQ_EV_ADD | select.KQ_EV_ONESHOT,
                fflags=0x20 | 0x02,
                data=math.ceil(ahead * 1e6),
            )
            port.control([event], 1)


def _cycle(session, realtime, start, packet, *, clock=None, fault=None):
    now = time.monotonic
    index = session.tick
    if clock is None:
        clock = {'read': now() - start}
    at = clock['read']
    deadline = (index + 1) * session.dt
    if realtime and at >= deadline:
        fault = '输入错过本周期截止时间'
    last = session.state
    cmd = session.step(packet, stop=fault, read_at=at if realtime else None)
    if 'ready' not in clock:
        clock['ready'] = now() - start
    late = clock['ready'] >= deadline
    stale = session._bank.expired(clock['ready']) if realtime else None
    if realtime and not cmd['stopped'] and (late or stale):
        # The late command never left the controller. Discard this uncommitted transition.
        reason = '运算错过本周期截止时间' if late else stale
        if session.trace is None:
            session.step(stop=reason)
        tr = session.trace
        tr['frames'] = tr['frames'][: index + 1]
        tr['frames'][-1] = last
        session._state = last
        session.tick = index + 1
        tr['events'] = [e for e in tr['events'] if e['start'] < index and e['end'] <= index]
        tr['calls'] = [c for c in tr['calls'] if c['end'] < index]
        error = dict(task='clock' if late else 'input', action=None, t=last['t'], reason=reason)
        tr.update(ok=False, first_unmet=error)
        cmd.update(
            t=last['t'],
            q=last['q'],
            done=True,
            stopped=True,
            failure=error,
            outputs=dict.fromkeys(session.outputs, False),
        )
    return dict(tick=index, samples=packet, clock=clock, command=cmd, fault=fault)


def _evaluate(a, p, source, session, records, mode, realtime):
    require(session.trace is not None, '输入记录未到程序终止边界')
    result, files = machine.review_trace(a, p, session.trace, 'mujoco')
    files['samples.json'] = {'mode': mode, 'realtime': realtime, 'records': records}
    delays = [r['clock']['ready'] - r['tick'] * p['dt'] for r in records] if realtime else []
    decisions = [e for e in session.trace['events'] if e['op'] == 'if']
    encoded = {key: v if isinstance(v, bytes) else encode(v) for key, v in files.items()}
    manifest = dict(
        format='rsq.control/1',
        plan=source,
        modules=p['modules'],
        mode=mode,
        ok=result['ok'],
        status='verified'
        if result['ok']
        else 'stopped'
        if records[-1]['command']['stopped']
        else 'failed',
        first_unmet=result['first_unmet'],
        scans=len(records),
        dt=p['dt'],
        duration=result['duration'],
        realtime=realtime,
        elapsed=records[-1]['clock']['ready'],
        peak_lateness=max(delays) if delays else None,
        missed=sum(r['clock']['ready'] >= (r['tick'] + 1) * p['dt'] for r in records) if realtime else 0,
        decisions=decisions,
        files={k: sha(v) for k, v in encoded.items()},
    )
    return manifest, encoded


def run(plan, directory, inputs=None, realtime=False, stream=False):
    require(not (stream and inputs is not None), '不能同时使用输入流和回放文件')
    a, p, source = _load(plan)
    schedule = _schedule(load(inputs)) if inputs else {}
    session = Session(a, p)
    mode = 'stream' if stream else 'file' if inputs else 'internal'
    records = []
    directory.mkdir(parents=True, exist_ok=False)
    port = _Stream() if stream else None
    start = time.monotonic()
    while session.trace is None:
        i = session.tick
        due = start + i * session.dt
        if realtime:
            _pace(due)
        if port:
            samples, fault = port.read(session, due + session.dt - time.monotonic() if realtime else 5.0)
        else:
            samples, fault = schedule.pop(i, []), None
        record = _cycle(session, realtime, start, samples, fault=fault)
        records.append(record)
        if port:
            print(encode(dict(type='command', **record['command'])).decode(), flush=True)
    require(not schedule or not session.trace['ok'], '输入文件含程序结束后的采样')
    manifest, data = _evaluate(a, p, source, session, records, mode, realtime)
    for key, blob in data.items():
        put(directory / key, blob)
    put(directory / 'run.json', manifest)
    return manifest


def audit(plan, directory):
    """The input image is replayed, never the recorded actuator commands."""
    a, p, source = _load(plan)
    data = load(directory / 'samples.json')
    require(isinstance(data, dict) and set(data) == {'mode', 'records', 'realtime'}, '输入记录字段异常')
    mode, records, rt = data['mode'], data['records'], data['realtime']
    require(mode in ('file', 'internal', 'stream') and type(rt) is bool, '错误的输入模式或时钟类型')
    require(isinstance(records, list) and 1 <= len(records) <= 100001, '缺少有效控制周期')
    session = Session(a, p)
    previous = 0.0
    actual = []
    for i, r in enumerate(records):
        require(
            isinstance(r, dict) and session.trace is None and isinstance(r.get('samples'), list),
            f'周期 {i} 多余或缺失',
        )
        samples = r['samples']
        require(mode != 'internal' or not samples, '内部反馈不得注入外部采样')
        clock = r.get('clock')
        require(
            isinstance(clock, dict)
            and set(clock) == {'read', 'ready'}
            and all(type(t) in (int, float) and math.isfinite(t) for t in clock.values())
            and previous <= clock['read'] <= clock['ready']
            and (not rt or clock['read'] + 1e-8 >= i * p['dt']),
            f'周期 {i} 的单调时钟不成立',
        )
        previous = clock['ready']
        fault = r.get('fault')
        if rt and clock['read'] >= (i + 1) * p['dt']:
            fault = '输入错过本周期截止时间'
        else:
            require(
                fault is None
                or (
                    mode == 'stream'
                    and not samples
                    and fault in ('输入等待超时', '输入流提前关闭', '输入行格式错误或周期不符')
                ),
                f'周期 {i} 的故障来源不符',
            )
        replayed = _cycle(session, rt, 0, samples, clock=clock, fault=fault)
        require(encode(r) == encode(replayed), f'周期 {i} 的输入与控制输出不一致')
        actual.append(replayed)
    expected, files = _evaluate(a, p, source, session, actual, mode, rt)
    require({f.name for f in directory.iterdir()} == set(files) | {'run.json'}, '控制记录目录成员不符')
    for filename, blob in dict(files, **{'run.json': encode(expected)}).items():
        path = directory / filename
        require(not path.is_symlink() and path.read_bytes() == blob, f'控制复判不符 {filename}')
    return dict(expected, reproduced=True)
