"""配置下发器：把 compiler 产出的 .cfg 灌进运行中的 eNSP 设备并保存。

移植自 dsh-ensp 的 provision.mjs，六个坑一个不落：

1. `!` / `#` 开头是注释，不能发给设备
2. 当前视图只看提示符，不数命令 —— 一条命令被拒计数就错位了
3. "already exists" 类报错是幂等，不是失败
4. 命令间视图可能漂移（比如 `quit` 多退了一层），每条前重新校准
5. 脚本自带的 `system-view` / `return` 与当前视图重复时跳过，
   否则 VRP 报 Unrecognized command 直接中断整批
6. `save` 要处理 `[Y/N]` 和可能的文件名二次确认

失败策略：单台设备内 fail-fast（一条失败立刻停），设备之间并行。
连锁失败比漏配更难排查。
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from .console import (
    BENIGN,
    ERROR_MARKERS,
    PROMPT_ANY,
    CommandFailed,
    ConsoleConfig,
    ConsoleError,
    ConsoleSession,
)
from .topology import TopoEntry, reachable_devices


@dataclass
class StepResult:
    line_no: int
    command: str
    ok: bool
    detail: str = ""


@dataclass
class DeviceResult:
    device: str
    model: str
    port: int
    ok: bool = False
    saved: bool = False
    steps: list[StepResult] = field(default_factory=list)
    error: str = ""

    @property
    def sent(self) -> int:
        return len(self.steps)

    @property
    def failed_step(self) -> StepResult | None:
        return next((s for s in self.steps if not s.ok), None)


def parse_script(text: str) -> list[tuple[int, str]]:
    """返回 (行号, 命令)。行号保留原始文件行号，报错时能直接跳过去。"""
    out: list[tuple[int, str]] = []
    for no, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("!") or s.startswith("#"):
            continue
        out.append((no, s))
    return out


def _failed(out: str) -> bool:
    body = "\n".join(out.strip().splitlines()[1:])
    if not any(m in body for m in ERROR_MARKERS):
        return False
    return not BENIGN.search(body)


def _wait_ready(sess: ConsoleSession, attempts: int = 20, delay: float = 1.5) -> bool:
    """设备冷启动要几十秒，console 起来前是哑的。"""
    for _ in range(attempts):
        sess.send_line("")
        out = sess.read_until(PROMPT_ANY, timeout=3)
        if PROMPT_ANY.search(out):
            return True
        time.sleep(delay)
    return False


def provision_device(
    entry: TopoEntry,
    text: str,
    *,
    host: str = "127.0.0.1",
    timeout: float = 15.0,
    save: bool = True,
) -> DeviceResult:
    res = DeviceResult(device=entry.name, model=entry.model, port=entry.com_port)
    steps = parse_script(text)
    if not steps:
        res.error = "配置为空"
        return res

    try:
        with ConsoleSession(ConsoleConfig(host=host, port=entry.com_port,
                                         timeout=timeout)) as sess:
            if not _wait_ready(sess):
                res.error = "设备无响应（可能在启动中或未点击启动）"
                return res
            sess.ensure_user_view()

            for line_no, cmd in steps:
                # 视图语句幂等化：重复的 system-view / return 会让整批中断
                if cmd == "system-view":
                    if sess.view != "user":
                        res.steps.append(StepResult(line_no, cmd, True, "已在系统视图，跳过"))
                        continue
                    sess.send_line(cmd)
                    out = sess.read_until(PROMPT_ANY, timeout=8)
                    ok = "[" in out
                    res.steps.append(StepResult(line_no, cmd, ok, out.strip()[-120:]))
                    if not ok:
                        res.error = "进不去 system-view"
                        return res
                    continue

                if cmd == "return":
                    if sess.view == "user":
                        res.steps.append(StepResult(line_no, cmd, True, "已在用户视图，跳过"))
                        continue
                    sess.send_line(cmd)
                    sess.read_until(PROMPT_ANY, timeout=5)
                    res.steps.append(StepResult(line_no, cmd, True))
                    continue

                # 视图漂移：被 `quit` 甩回用户视图后，后续命令全部无效
                if sess.view == "user":
                    sess.ensure_system_view()

                try:
                    out = sess.run(cmd, check=False, timeout=timeout)
                except ConsoleError as e:
                    res.steps.append(StepResult(line_no, cmd, False, str(e)))
                    res.error = f"第 {line_no} 行 {cmd!r} 无响应"
                    return res

                ok = not _failed(out)
                res.steps.append(StepResult(line_no, cmd, ok, out.strip()[-160:]))
                if not ok:
                    res.error = f"第 {line_no} 行被拒绝：{cmd}"
                    return res

            if save:
                out = sess.save()
                res.saved = "successfully" in out.lower() or "成功" in out
                if not res.saved:
                    res.error = "save 未确认成功"
                    return res

        res.ok = True
    except (OSError, ConsoleError) as e:
        res.error = f"{type(e).__name__}: {e}"
    return res


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def find_config(cfg_dir: Path, device: str) -> Path | None:
    """按设备名找 .cfg，容忍 slug 差异（HQ-Core / hq_core / HQCore）。"""
    want = _norm(device)
    for p in cfg_dir.glob("*.cfg"):
        if _norm(p.stem) == want:
            return p
    return None


def provision_all(
    topo_path: str,
    cfg_dir: str,
    *,
    host: str = "127.0.0.1",
    jobs: int = 6,
    save: bool = True,
    timeout: float = 15.0,
    dry_run: bool = False,
) -> list[DeviceResult]:
    entries = reachable_devices(topo_path)
    cdir = Path(cfg_dir)

    plan: list[tuple[TopoEntry, str]] = []
    skipped: list[DeviceResult] = []
    for e in entries:
        # AP 没有完整的 VRP（不支持 sysname / 接口配置），配置由 AC 通过
        # CAPWAP 下发；手工灌 cfg 必然在第一条 sysname 就失败
        if e.model.startswith("AP"):
            skipped.append(DeviceResult(e.name, e.model, e.com_port,
                                        error="AP 由 AC 下发，跳过"))
            continue
        cfg = find_config(cdir, e.name)
        if cfg is None:
            r = DeviceResult(e.name, e.model, e.com_port, error="没有对应的 .cfg")
            skipped.append(r)
            continue
        plan.append((e, cfg.read_text(encoding="utf-8")))

    if dry_run:
        for e, text in plan:
            print(f"[dry] {e.name:<16} {e.model:<10} :{e.com_port} "
                  f"{len(parse_script(text))} 条命令")
        return skipped

    results: list[DeviceResult] = []
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = {
            pool.submit(provision_device, e, text,
                        host=host, timeout=timeout, save=save): e
            for e, text in plan
        }
        for fut in as_completed(futures):
            results.append(fut.result())
    return skipped + results


def report(results: list[DeviceResult]) -> str:
    lines = []
    okn = sum(1 for r in results if r.ok)
    lines.append(f"下发结果：{okn}/{len(results)} 台成功")
    for r in sorted(results, key=lambda x: x.device):
        mark = "OK  " if r.ok else "FAIL"
        saved = " saved" if r.saved else ""
        lines.append(f"  {mark} {r.device:<18} {r.model:<10} :{r.port:<6}"
                     f"{r.sent:>3} 条{saved}")
        if not r.ok:
            lines.append(f"       └ {r.error}")
            bad = r.failed_step
            if bad:
                lines.append(f"         第 {bad.line_no} 行: {bad.command}")
                for ln in bad.detail.splitlines()[-3:]:
                    lines.append(f"         | {ln}")
    return "\n".join(lines)
