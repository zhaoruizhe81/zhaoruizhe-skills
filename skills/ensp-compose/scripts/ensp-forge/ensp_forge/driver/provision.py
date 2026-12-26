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
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from ..lib.models import list_models
from .console import (
    _looks_like_error as _failed,
    saved_name_matches,
    PROMPT_ANY,
    ConsoleConfig,
    ConsoleError,
    ConsoleSession,
)
from .topology import TopoEntry, checked_devices

_AP_MODELS = frozenset(list_models("ap"))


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
    skipped: bool = False
    not_run: bool = False
    planned: int | None = None  # 预演命令数，实际发送数仍由 steps 计算

    @property
    def sent(self) -> int:
        return len(self.steps)

    @property
    def failed_step(self) -> StepResult | None:
        return next((s for s in self.steps if not s.ok), None)


def parse_script(text: str) -> list[tuple[int, str]]:
    """返回 (行号, 命令)。行号保留原始文件行号，报错时能直接跳过去。"""
    out: list[tuple[int, str]] = []
    for no, raw in enumerate(text.removeprefix("\ufeff").splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("!") or s.startswith("#"):
            continue
        out.append((no, s))
    return out


def _script_error(steps: list[tuple[int, str]], device: str, model: str = '') -> str:
    if not steps:
        return "配置为空"
    in_vlanif = False
    for line_no, cmd in steps:
        parts = cmd.split(maxsplit=1)
        if parts[0].lower() in ('interface', 'quit', 'return', 'system-view'):
            in_vlanif = bool(re.match(r'interface\s+vlanif', cmd, re.I))
        if model == 'S5700' and in_vlanif and parts[0].lower() == 'traffic-filter':
            return f'第 {line_no} 行 S5700 在 Vlanif 下的 traffic-filter 可能全局生效，请指定物理接口'
        if parts[0].lower() == "sysname" and parts[1:] != [device]:
            return f"第 {line_no} 行 {cmd!r} 与拓扑设备名 {device!r} 不一致"
    return ""


def _acl_already_applied(sess, section: str, cmd: str, out: str) -> bool:
    # S5700 拒绝重写正在引用的 ACL。仅在原视图读到相同命令才可继续。
    if not ((cmd.startswith('rule ') and section.startswith('acl number ')
             and 'forbidden to be modified' in out) or
            (cmd.startswith('traffic-filter ') and section.startswith('interface ')
             and 'same acl or rule repeatedly' in out)):
        return False
    current = sess.run('display this', check=False)
    if _failed(current):
        return False
    for block in current.split('#'):
        lines = [' '.join(line.lower().split()) for line in block.strip().splitlines()]
        if lines and lines[0] == section and cmd in lines[1:]:
            return True
    return False


def _view_changed(out: str, command: str) -> bool:
    # 读超时时会话仍可能缓存旧提示符，只核对这次响应的最后一行。
    lines = out.rstrip().splitlines()
    prompt = lines[-1].strip() if lines else ""
    left, right = "[]" if command == "system-view" else "<>"
    return (prompt.startswith(left) and prompt.endswith(right)
            and PROMPT_ANY.fullmatch(prompt) is not None and not _failed(out, command))


def _wait_ready(sess: ConsoleSession, attempts: int = 20, delay: float = 1.5) -> bool:
    """设备冷启动要几十秒，console 起来前是哑的。"""
    for _ in range(attempts):
        sess.send_line("")
        out = sess.read_until(PROMPT_ANY, timeout=3, partial=True)
        if PROMPT_ANY.search(out):
            return True
        time.sleep(delay)
    return False


def _is_ap(entry: TopoEntry) -> bool:
    return entry.model in _AP_MODELS or entry.model.startswith("AP")


def provision_device(
    entry: TopoEntry,
    text: str,
    *,
    host: str = "127.0.0.1",
    timeout: float = 15.0,
    save: bool = True,
) -> DeviceResult:
    res = DeviceResult(device=entry.name, model=entry.model, port=entry.com_port)
    if _is_ap(entry):
        res.ok = res.skipped = True
        return res
    steps = parse_script(text)
    res.error = _script_error(steps, entry.name, entry.model)
    if res.error:
        return res

    try:
        with ConsoleSession(ConsoleConfig(host=host, port=entry.com_port,
                                         timeout=timeout)) as sess:
            if not _wait_ready(sess):
                res.error = "设备无响应（可能在启动中或未点击启动）"
                return res
            sess.ensure_user_view()

            section = ''
            for line_no, cmd in steps:
                # 视图语句幂等化：重复的 system-view / return 会让整批中断
                action = cmd.lower()
                if action in ("system-view", "return"):
                    section = ''
                    target = "system" if action == "system-view" else "user"
                    if sess.view == target:
                        res.steps.append(StepResult(line_no, cmd, True, "已在目标视图，跳过"))
                        continue
                    sess.send_line(cmd)
                    out = sess.read_until(PROMPT_ANY, timeout=8 if target == "system" else 5)
                    ok = _view_changed(out, action)
                    res.steps.append(StepResult(line_no, cmd, ok, out.strip()[-120:]))
                    if not ok:
                        res.error = f"第 {line_no} 行 {cmd} 视图切换失败"
                        return res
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

                ok = not _failed(out, cmd) or _acl_already_applied(sess, section, action, out)
                if action.startswith(('acl number ', 'interface ')):
                    section = action
                elif action == 'quit':
                    section = ''
                res.steps.append(StepResult(line_no, cmd, ok, out.strip()[-160:]))
                if not ok:
                    res.error = f"第 {line_no} 行被拒绝：{cmd}"
                    return res

            if save:
                out = sess.save()
                if _failed(out) or not (re.search(r"\bsuccessfully\b", out, re.I) or "成功" in out):
                    res.error = "save 未确认成功"
                    return res
                # 刚启动的设备可能报告成功却没有写入 flash。只认完整的配置行。
                out = sess.run("display saved-configuration | include sysname",
                               check=False, timeout=timeout)
                if _failed(out) or not saved_name_matches(out, f'sysname {entry.name}'):
                    res.error = f"保存核验失败，未找到 sysname {entry.name}"
                    return res
                res.saved = True

        res.ok = True
    except (OSError, ConsoleError) as e:
        res.error = f"{type(e).__name__}: {e}"
    return res


def _norm(name: str) -> str:
    return "".join(c for c in name.lower() if c.isalnum())


def _config_candidates(cfg_dir: Path, device: str) -> list[Path]:
    want = _norm(device)
    matches = []
    for path in cfg_dir.glob("*.cfg"):
        if not path.is_file():
            continue
        if path.stem == device:
            return [path]
        if want and _norm(path.stem) == want:
            matches.append(path)
    return matches


def find_config(cfg_dir: Path, device: str) -> Path | None:
    """优先精确同名，只有唯一匹配时才容忍标点和大小写差异。"""
    matches = _config_candidates(cfg_dir, device)
    return matches[0] if len(matches) == 1 else None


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
    """每台可达设备返回一条结果。空列表表示拓扑中没有可达设备。"""
    entries = checked_devices(topo_path)
    cdir = Path(cfg_dir)
    aliases = Counter(_norm(e.name) for e in entries if not _is_ap(e))

    plan: list[tuple[TopoEntry, str]] = []
    results: list[DeviceResult] = []
    for e in entries:
        r = DeviceResult(e.name, e.model, e.com_port, planned=0 if dry_run else None)
        if _is_ap(e):
            r.ok = r.skipped = True
            results.append(r)
            continue
        matches = _config_candidates(cdir, e.name)
        if not matches:
            r.error = "没有对应的 .cfg"
        elif len(matches) > 1 or (matches[0].stem != e.name and aliases[_norm(e.name)] > 1):
            r.error = f"配置名冲突，请使用精确文件名 {e.name}.cfg"
        else:
            try:
                text = matches[0].read_text(encoding="utf-8")
            except (OSError, UnicodeError) as exc:
                r.error = f"读取配置失败：{exc}"
            else:
                steps = parse_script(text)
                r.error = _script_error(steps, e.name, e.model)
                r.ok = not r.error
                if dry_run:
                    r.planned = len(steps)
                elif r.ok:
                    plan.append((e, text))
                    continue
        results.append(r)

    if not plan:
        return results

    if jobs < 1:
        raise ValueError('jobs 必须为正整数')
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for i in range(0, len(plan), jobs):
            if any(not r.ok for r in results):
                results.extend(DeviceResult(e.name, e.model, e.com_port, not_run=True,
                                            error='预检或前一批失败，未执行') for e, _ in plan[i:])
                break
            futures = {pool.submit(provision_device, e, text, host=host, timeout=timeout,
                                   save=save): e for e, text in plan[i:i+jobs]}
            for fut in as_completed(futures):
                e = futures[fut]
                try:
                    results.append(fut.result())
                except Exception as exc:
                    results.append(DeviceResult(e.name, e.model, e.com_port, error=str(exc)))
    return results


def report(results: list[DeviceResult]) -> str:
    if not results:
        return "FAIL 拓扑中没有可达设备，请检查设备及 com_port"
    targets = [r for r in results if not r.skipped]
    title = "[dry] 预演结果" if results[0].planned is not None else "下发结果"
    summary = f"{sum(r.ok for r in targets)}/{len(targets)} 台成功" if targets else "无需下发"
    lines = [f"{title}：{summary}，跳过 {len(results) - len(targets)} 台"]
    if results[0].planned is None:
        for label, group in [('已修改', [r.device for r in targets if r.ok and r.sent]),
                             ('失败（可能部分生效）', [r.device for r in targets if not r.ok and not r.not_run]),
                             ('未执行', [r.device for r in targets if r.not_run])]:
            if group:
                lines.append(label + ' ' + ', '.join(sorted(group)))
    for r in sorted(results, key=lambda x: x.device):
        if r.skipped:
            lines.append(f"  SKIP {r.device:<18} {r.model:<10} AP 由 AC 下发")
            continue
        mark = '未执行' if r.not_run else ('OK  ' if r.ok else 'FAIL')
        saved = " saved" if r.saved else ""
        count = r.planned if r.planned is not None else r.sent
        lines.append(f"  {mark} {r.device:<18} {r.model:<10} :{r.port:<6}"
                     f"{count:>3} 条{saved}")
        if not r.ok:
            lines.append(f"       └ {r.error}")
            bad = r.failed_step
            if bad:
                lines.append(f"         第 {bad.line_no} 行: {bad.command}")
                for ln in bad.detail.splitlines()[-3:]:
                    lines.append(f"         | {ln}")
    return "\n".join(lines)
