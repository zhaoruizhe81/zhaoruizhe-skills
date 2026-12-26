"""Read-only readiness checks for eNSP consoles."""

import re
import time
from concurrent.futures import ThreadPoolExecutor

from .console import ConsoleConfig, ConsoleError, ConsoleSession, PROMPT_ANY
from .provision import _is_ap
from .topology import TopoEntry, checked_devices


VERSION = re.compile(r'(?im)^\s*VRP\s*(?:\(R\))?\s*software,\s*Version\s+(\d+(?:\.\d+)+)\b')
PROMPT = re.compile(r'<[\w.-]+>|\[[~*]?[\w./-]+\]')


def probe(cfg: ConsoleConfig) -> tuple[bool, str]:
    try:
        with ConsoleSession(cfg) as session:
            prompt = session.prompt()
            if not PROMPT.fullmatch(prompt):
                if session.boot_progress:
                    return False, 'BOOTING 仅见启动进度 ##，持续出现时检查 VBoxServer 日志和 TCP 56789'
                return False, 'NO_PROMPT 未取得 VRP 提示符'
            # Keep the current view and require a complete response to the command.
            session.send_line('display version')
            output = session.read_until(PROMPT_ANY)
            version = VERSION.search(output)
            if version and session.prompt() == prompt:
                return True, f'READY {prompt} VRP {version[1]}'
            return False, 'UNVERIFIED 未确认 VRP 版本或原提示符'
    except ConsoleError:
        return False, 'INCOMPLETE 控制台断开或响应超时'
    except OSError as exc:
        return False, f'TCP_ERROR {exc}'


def doctor(args) -> int:
    if args.wait < 0 or (args.port is not None and not 1 <= args.port <= 65535):
        raise ValueError('等待时间须非负，控制台端口须为 1 至 65535')
    if args.port is not None:
        entries = [TopoEntry('console', '', args.port, '')]
    else:
        entries = [e for e in checked_devices(args.topo) if not _is_ap(e)]
    if not entries:
        raise ValueError('没有可检查的 VRP 控制台')

    def check(entry):
        cfg = ConsoleConfig(host=args.host, port=entry.com_port, timeout=5)
        deadline = time.monotonic() + args.wait
        while True:
            ok, message = probe(cfg)
            remaining = deadline - time.monotonic()
            if ok or remaining <= 0:
                print(f'{entry.name} :{entry.com_port} {message}', flush=True)
                return ok
            time.sleep(min(3, remaining))

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(check, entries))
    return 0 if all(results) else 7
