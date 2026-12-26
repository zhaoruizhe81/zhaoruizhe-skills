"""同一轮内同时确认所有规划控制台与动态协议。"""

import time
from math import isfinite
from concurrent.futures import ThreadPoolExecutor

from .acceptance import derive_checks, _eval, display_matches
from .console import ConsoleConfig, ConsoleError, ConsoleSession, PROMPT_ANY
from .doctor import VERSION, PROMPT
from .provision import _is_ap
from .topology import checked_devices


def converge(plan, topo, *, host='127.0.0.1', jobs=4, wait=180, interval=3):
    if not isfinite(wait) or not isfinite(interval) or wait < 0 or interval <= 0 or jobs < 1:
        raise ValueError('等待时间须非负，探测间隔和并发数须为正')
    entries = {e.name: e for e in checked_devices(topo) if not _is_ap(e)}
    expected = {d.name: d.model for d in plan.devices if d.spec.console and d.spec.category != 'ap'}
    if not expected or expected != {k: v.model for k, v in entries.items()}:
        raise ValueError('规划与拓扑的 VRP 设备清单不一致或为空')
    checks = [c for c in derive_checks(plan) if c.kind in ('ospf', 'dhcp', 'dhcp_interface', 'ap', 'vap') and not c.manual]
    start = time.monotonic()
    deadline = start + wait
    timings = []

    def poll(entry):
        name = entry.name
        began = time.monotonic()
        state = {'vrp': False, **{c.kind: False for c in checks if c.device == name}}
        result = dict(device=name, checks=state)

        def budget():
            remaining = deadline - time.monotonic() if wait else 5
            if remaining <= 0:
                raise TimeoutError('本轮已到截止时间')
            return min(5, remaining)

        def command(cmd):
            t = time.monotonic()
            try:
                seconds = budget()
                s.send_line(cmd)
                return s.read_until(PROMPT_ANY, timeout=seconds)
            finally:
                timings.append(dict(device=name, command=cmd, seconds=time.monotonic()-t))

        try:
            with ConsoleSession(ConsoleConfig(host=host, port=entry.com_port, timeout=budget())) as s:
                prompt = s.prompt()
                if not PROMPT.fullmatch(prompt):
                    result['reason'] = 'BOOTING' if s.boot_progress else 'NO_PROMPT'
                    return result
                if prompt not in (f'<{name}>', f'[{name}]', f'[~{name}]', f'[*{name}]'):
                    result['reason'] = f'控制台设备名不符，期望 {name}，实际提示符 {prompt}'
                    return result
                if prompt != f'<{name}>':
                    s.ensure_user_view()
                    prompt = f'<{name}>'
                reply = command('display version')
                version = display_matches(name, 'display version', reply) and VERSION.search(reply)
                if not version or s.prompt() != prompt:
                    result['reason'] = 'VRP 版本或提示符不完整'
                    return result
                state['vrp'] = True
                result['version'] = version[1]
                completed = set()
                for c in checks:
                    if c.device == name:
                        ok = _eval(c, command(c.command))[0]
                        if s.prompt() != prompt:
                            state['vrp'] = False
                            result['reason'] = '探测中控制台提示符变化'
                            return result
                        state[c.kind] = ok and (c.kind not in completed or state[c.kind])
                        completed.add(c.kind)
        except (ConsoleError, OSError) as exc:
            state['vrp'] = False
            result['reason'] = type(exc).__name__
        finally:
            timings.append(dict(device=name, seconds=time.monotonic()-began))
        return result

    rounds = 0
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        while True:
            rounds += 1
            states = list(pool.map(poll, entries.values()))
            missing = [f"{r['device']}/{k}" for r in states for k, ok in r['checks'].items() if not ok]
            remaining = deadline - time.monotonic()
            if not missing or remaining <= 0 or not wait:
                break
            time.sleep(min(interval, remaining))
            if time.monotonic() >= deadline:
                break
    return dict(ok=not missing, rounds=rounds, devices=states, pending=missing,
                seconds=time.monotonic()-start, timings=timings)
