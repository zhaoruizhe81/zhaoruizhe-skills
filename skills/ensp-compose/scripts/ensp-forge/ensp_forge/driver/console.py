"""Console 会话：telnet 到 eNSP 设备的虚拟串口。

eNSP 给每台设备开一个 TCP 端口（.topo 里的 `com_port`），后面挂的是
真正的 VRP 串口。协议是 telnet，但要自己处理三件事，否则读输出会卡死：

1. **IAC 协商**：eNSP 会主动 WILL/DO 一堆选项，不回应它就一直重发
2. **分页**：输出超过一屏出现 `---- More ----`，会话就此凝固，必须送空格
3. **提示符**：判断当前视图只能看提示符形状，不能数命令条数 ——
   任何一条命令被拒，计数就和实际视图错开了
"""

from __future__ import annotations

import codecs
import re
import socket
import time
from dataclasses import dataclass

IAC = 0xFF
WILL, WONT, DO, DONT = 0xFB, 0xFC, 0xFD, 0xFE
SB, SE = 0xFA, 0xF0

MORE_PATTERN = re.compile(r"----\s*More\s*----", re.IGNORECASE)
CONFIRM_ASK = re.compile(r"(?:\[Y/N\]|\(y/n\)|Continue\?)\s*(?:\[[yn]\])?\s*:?\s*$", re.I)
PROMPT_USER = re.compile(r"<([\w\-\.]+)>\s*$")
# 提示符内部**允许**含 `/` —— 接口视图的提示符长这样：
#   [BR1-AR1-GigabitEthernet0/0/0.50]
# 早先为了排除 `[Y/N]` 把斜杠也排掉了，结果所有接口视图的命令都等不到
# 提示符，每条硬等满 timeout，AR 的百来条配置能拖二十分钟。
# 只排除具体的交互询问，保留单字符主机名。
PROMPT_ANY = re.compile(
    r"(<[^<>\[\]\r\n]+>|\[(?!(?:y/n|yes/no)\])[^<>\[\]\r\n]+\])\s*$", re.I)
COMMAND_END = re.compile(f"{CONFIRM_ASK.pattern}|{PROMPT_ANY.pattern}", re.I)
FILE_ASK = re.compile(r"(?:file ?name)[^\r\n]*:\s*$", re.I)
SAVE_END = re.compile(f"{COMMAND_END.pattern}|{FILE_ASK.pattern}", re.I)
ERROR_MARKERS = ("Error:", "Wrong parameter", "Unrecognized command",
                 "Incomplete command", "Too many parameters", "Ambiguous command")

# 这些"错误"说明配置项已存在，重复下发是幂等的，不是失败
BENIGN = re.compile(
    r"already exists|already been created|is already configured|"
    r"has been configured|has been configed|already configured|"
    r"route already exists|ACL rule already exists|already in this vlan|"
    r"has been enabled|has been created|is already enabled|"
    r"already existed|already a L2 interface|"
    # AC 的 security 命令会弹 [Y/N] 确认，回完 y 后设备仍会回一句
    # "Please choose 'YES' or 'NO' first"，这是确认流程的正常回声，不是失败
    r"Please choose 'YES' or 'NO'",
    re.IGNORECASE,
)


# 这些词出现在提示符里说明正处于某个子视图（接口 / 协议 / ACL / VLAN 等）
SUB_VIEW_HINTS = (
    "gigabitethernet", "ethernet", "serial", "vlanif", "loopback", "null",
    "interface", "ospf", "acl", "vlan", "aaa", "region", "tunnel",
    "ip-pool", "user-interface", "isis", "bgp", "msdp", "pim",
)


class ConsoleError(RuntimeError):
    pass


class CommandFailed(ConsoleError):
    def __init__(self, command: str, output: str):
        self.command = command
        self.output = output
        tail = "\n".join(output.strip().splitlines()[-6:])
        super().__init__(f"命令被拒绝：{command}\n输出末尾：\n{tail}")


@dataclass
class ConsoleConfig:
    host: str = "127.0.0.1"
    port: int = 0
    timeout: float = 15.0
    inter_command_delay: float = 0.05


class ConsoleSession:
    """一条到设备的 console 连接。用 with 管理生命周期。"""

    def __init__(self, cfg: ConsoleConfig):
        self.cfg = cfg
        self.sock: socket.socket | None = None
        self._buf = ""
        self._iac_tail = b""
        self._decoder = codecs.getincrementaldecoder('utf-8')('replace')
        # read_until 命中提示符后会把 _buf 清空，视图判断得靠这份快照，
        # 否则每次命令结束 prompt() 都是空的、view 恒为 unknown
        self._last_prompt = ""
        self.boot_progress = False

    def __enter__(self) -> ConsoleSession:
        try:
            self.open()
        except Exception:
            self.close()
            raise
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ── 连接 ──
    def open(self) -> None:
        self.sock = socket.create_connection(
            (self.cfg.host, self.cfg.port), timeout=self.cfg.timeout)
        self.sock.settimeout(self.cfg.timeout)
        # 设备启动后第一波横幅可能还没结束，先潦草收一下
        self._drain(0.5)
        # 横幅里已经带提示符就直接收下并清空缓冲，
        # 否则下一条命令的 read_until 会命中这份残留、误以为自己执行完了
        m = PROMPT_ANY.search(self._buf)
        if m:
            self._last_prompt = m.group(0).strip()
            self._buf = ""
        else:
            # 有时只有 "Press ENTER to get started"，敲一下催出提示符
            self.send_line("")
            banner = self.read_until(PROMPT_ANY, timeout=min(8, self.cfg.timeout), partial=True)
            self.boot_progress = bool(re.search(r'#(?:[\s\x00]*#)+', banner))

    def close(self) -> None:
        if self.sock:
            try:
                self.sock.close()
            finally:
                self.sock = None

    # ── 收发 ──
    def _strip_iac(self, data: bytes) -> bytes:
        data = self._iac_tail + data
        out = bytearray()
        i = 0
        n = len(data)
        while i < n:
            b = data[i]
            if b != IAC:
                out.append(b)
                i += 1
                continue
            if i + 1 >= n:
                break
            cmd = data[i + 1]
            if cmd in (WILL, DO, WONT, DONT) and i + 2 >= n:
                break
            if cmd in (WILL, DO):
                # 一律拒绝：我们不需要回显协商、终端类型协商之类的任何选项
                opt = data[i + 2]
                self.sock.sendall(bytes([IAC, DONT if cmd == WILL else WONT, opt]))
                i += 3
            elif cmd in (WONT, DONT):
                i += 3
            elif cmd == SB:
                end = data.find(bytes([IAC, SE]), i)
                if end == -1:
                    break
                i = end + 2
            elif cmd == IAC:
                out.append(IAC)
                i += 2
            else:
                i += 2
        self._iac_tail = data[i:]
        return bytes(out)

    def _recv_once(self) -> str:
        assert self.sock is not None
        chunk = self.sock.recv(4096)
        if not chunk:
            raise ConsoleError("连接被设备关闭")
        self._buf += self._decoder.decode(self._strip_iac(chunk))
        return self._buf

    def _drain(self, seconds: float) -> str:
        """读掉积压数据但保留在 _buf 里 —— 开机横幅往往已经带着提示符，
        丢掉它就得再敲一次回车才能重新拿到。"""
        assert self.sock is not None
        self._settle(seconds, time.monotonic() + seconds)
        # 只留尾部，避免长时间空闲堆积
        if len(self._buf) > 8192:
            self._buf = self._buf[-8192:]
        return self._buf

    def _settle(self, seconds: float, deadline: float) -> None:
        """读到静默为止，把尾巴一起收进 _buf。

        eNSP 的 console 代理对每条命令都回**两个**提示符
        （`[Huawei]\\r\\n[Huawei]`）。命中第一个就返回的话，第二个会留在
        socket 里，下一条命令的 read_until 立刻命中它、误以为自己执行完了。
        """
        assert self.sock is not None
        try:
            while (remaining := deadline - time.monotonic()) > 0:
                self.sock.settimeout(min(seconds, remaining))
                self._recv_once()
        except (socket.timeout, TimeoutError):
            pass
        finally:
            self.sock.settimeout(self.cfg.timeout)

    def read_until(self, pattern: re.Pattern, timeout: float | None = None,
                   *, partial: bool = False) -> str:
        """按单次命令的总时限读到匹配，只有启动探测可接收不完整回显。"""
        assert self.sock is not None
        deadline = time.monotonic() + (self.cfg.timeout if timeout is None else timeout)
        while True:
            if pattern.search(self._buf):
                self._settle(0.15, deadline)
                if pattern.search(self._buf):
                    text, self._buf = self._buf, ""
                    m = PROMPT_ANY.search(text)
                    self._last_prompt = m[1] if m and not CONFIRM_ASK.search(text) else ""
                    return text
            if MORE_PATTERN.search(self._buf):
                self._buf = MORE_PATTERN.sub("", self._buf)
                self.sock.sendall(b" ")
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                self.sock.settimeout(remaining)
                self._recv_once()
            except (socket.timeout, TimeoutError):
                break
            finally:
                self.sock.settimeout(self.cfg.timeout)
        text, self._buf, self._last_prompt = self._buf, "", ""
        if partial:
            return text
        raise ConsoleError(f"等待控制台响应超时，末尾：{text[-120:]!r}")

    def send_line(self, text: str) -> None:
        assert self.sock is not None
        self.sock.sendall(text.encode("utf-8") + b"\r\n")

    # ── 高层 ──
    def prompt(self) -> str:
        m = PROMPT_ANY.search(self._buf)
        if m:
            return m.group(1)
        return self._last_prompt

    @property
    def view(self) -> str:
        """user / system / sub / unknown。

        不能用"提示符里有没有连字符"来判子视图 —— 设备名本身常带连字符
        （`[HQ-AR1]` 是系统视图，`[HQ-AR1-ospf-1]` 才是子视图）。
        """
        p = self.prompt()
        if not p:
            return "unknown"
        if p.startswith("<"):
            return "user"
        inner = p[1:-1]
        if inner.startswith("~"):
            return "sub"
        low = inner.lower()
        if any(h in low for h in SUB_VIEW_HINTS):
            return "sub"
        return "system"

    def _refresh_prompt(self) -> str:
        """发一个空回车，拿设备当前的**真实**提示符。

        `_last_prompt` 是上一次读到的值，设备可能已经被旁路改过视图
        （上一次下发的尾部 `quit`、被中断的脚本残留），拿它判视图会错。
        """
        if PROMPT_ANY.search(self._buf):
            return self.prompt()
        self.send_line("")
        self.read_until(PROMPT_ANY, timeout=6)
        return self.prompt()

    def ensure_user_view(self) -> None:
        """从任意视图退回用户视图。"""
        for _ in range(8):
            if self._refresh_prompt().startswith("<"):
                return
            self.send_line("return")
            self.read_until(PROMPT_ANY, timeout=self.cfg.timeout)
        raise ConsoleError(f"回不到用户视图，当前提示符 {self.prompt()!r}")

    def ensure_system_view(self) -> None:
        self.ensure_user_view()
        self.send_line("system-view")
        out = self.read_until(PROMPT_ANY, timeout=self.cfg.timeout)
        # 用视图判定而不是找 "["：慢速虚拟机上回显里可能带方括号
        if not self.prompt().startswith("["):
            raise ConsoleError(f"进不去 system-view：{out.strip()[-200:]!r}")

    def run(self, command: str, *, check: bool = True,
            timeout: float | None = None) -> str:
        """执行一条命令并读到下一个提示符。

        `check=True` 时，输出里出现错误标记就抛 CommandFailed ——
        但"已存在"类错误放行，那是重复下发，不是失败。
        """
        if not command.lstrip().lower().startswith("display ") and self.view in ("user", "unknown"):
            self.ensure_system_view()
        assert self.sock is not None
        self.sock.sendall(command.encode('utf-8') + b'\r')
        out = self.read_until(COMMAND_END, timeout=timeout)
        # 有些命令会追问 Y/N（AC 的 security、STP 模式切换等）。
        # 不回应的话，下一个 read_until 会读到 "Please choose 'YES' or 'NO'"。
        if CONFIRM_ASK.search(out):
            self.sock.sendall(b"y\r")
            out += self.read_until(PROMPT_ANY, timeout=timeout)
        if check and _looks_like_error(out, command):
            raise CommandFailed(command, out)
        if self.cfg.inter_command_delay:
            time.sleep(self.cfg.inter_command_delay)
        return out

    def save(self) -> str:
        """save 会问 `Are you sure to continue? (y/n)[n]:`。

        两个坑：
        - 命令必须只发 `\\r`。用 `\\r\\n` 时，多出的 `\\n` 会被设备当成
          对 `(y/n)` 的空回车，默认取 `n`，配置根本没保存。
        - `(y/n)[n]:` 之后设备在等输入，此时不能按提示符去读。
        """
        self.ensure_user_view()
        assert self.sock is not None
        self.sock.sendall(b"save\r")
        out = self.read_until(SAVE_END, timeout=20)
        if CONFIRM_ASK.search(out):
            self.sock.sendall(b"y\r")
            out += self.read_until(SAVE_END, timeout=90)
        if FILE_ASK.search(out):
            self.sock.sendall(b"\r")
            out += self.read_until(PROMPT_ANY, timeout=90)
        return out


def prompt_matches(device, out):
    lines = out.strip().splitlines()
    expected = f'<{device}>'
    if not lines or lines[-1].strip() != expected:
        return False
    for line in lines:
        # VRP 的版本号和 IPv6 表头也带方括号。
        if re.fullmatch(r'\[V\d+R\d+C\d+\]', line.strip()) or line.lstrip().startswith('[IPv6 Address] '):
            continue
        prompt = re.match(r'\s*(<[^<>]+>|\[[^\[\]]+\])', line)
        if prompt and prompt[1] != expected:
            return False
    return True


def display_matches(device, command, out):
    if not prompt_matches(device, out) or MORE_PATTERN.search(out) or any(s in out for s in ERROR_MARKERS):
        return False
    lines = out.strip().splitlines()
    first = ' '.join(lines[0].removeprefix(f'<{device}>').split())
    if first != command:
        # 首启导入的短配置有时紧跟在命令回显之后，没有换行。
        if not command.endswith(' | include sysname') or first != f'{command} sysname {device}':
            return False
    for i, line in enumerate(lines[1:], 1):
        line = line.strip()
        if line.startswith(f'<{device}>'):
            return all(x.strip() in ('', f'<{device}>') for x in lines[i:])
        if re.match(r'(?i)^display\s+', line):
            return False
    return False


def config_name_matches(out: str, expected: str, command: str) -> bool:
    device = expected.removeprefix('sysname ')
    lines = [' '.join(line.split()) for line in out.strip().splitlines()]
    if not lines:
        return False
    lines[0] = lines[0].removeprefix(f'<{device}>').strip().removeprefix(command + ' ')
    return [line for line in lines if line.lower().startswith('sysname ')] == [expected]


def saved_name_matches(out: str, expected: str) -> bool:
    command = 'display saved-configuration | include sysname'
    return (display_matches(expected.removeprefix('sysname '), command, out)
            and config_name_matches(out, expected, command))


def _looks_like_error(out: str, command: str = "") -> bool:
    for line in out.splitlines():
        if line.strip() == command or not any(m in line for m in ERROR_MARKERS):
            continue
        if re.search(r'does not exist|has been deleted', line, re.I):
            if command.lower().startswith('undo '):
                continue
            return True
        if not BENIGN.search(line):
            return True
    return False
