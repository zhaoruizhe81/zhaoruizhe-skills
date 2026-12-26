"""eNSP 机型接口表 —— 扁平索引与 VRP 接口名的唯一换算依据。

这份表是全网唯一同时做对三件事的实现：

1. **分组边界**：AR2220 的 GE 口在 .topo 里是 `GE count=1` + `GE count=2` 两组，
   写成一组 `count=3` 不会展开成 0/1/2，eNSP 会静默白屏。
2. **每组起始编号**：第一组从 0 起，第二组从 1 起。统一按 base 读会让
   GE0/0/0 出现两次，所有连线错位一格。
3. **CLI 前缀覆盖**：防火墙在文件里存 `GE`，命令行却是 `GigabitEthernet1/0/x`；
   PC 存 `GE`，命令行是 `Ethernet0/0/1`。文件词汇和 VRP 词汇不是一套。

来源：dsh-ensp src/core/models.mjs（跨 eNSP 自带 40 个样例回归数出来的），
补充机型取自 EnspTopo device_library.py，标注 verified=False。

索引方向：`srcIndex`/`tarIndex` 是**跨全部接口组连续编号的扁平索引**，从 0 起。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IfaceGroup:
    """一个接口组，对应 .topo 里一行 `<interface>`。

    eNSP 文件只记录 *数量*，不记录起始编号 —— 起始编号由机型隐含决定，
    所以必须由本表提供，不能从文件反推。
    """

    sztype: str      # "Ethernet" | "Serial"
    name: str        # interfacename：GE | Ethernet | Serial
    count: int
    first: int       # 该组在 CLI 里的第一个编号
    cli: str         # VRP 前缀，如 GigabitEthernet0/0/

    def flat_ports(self) -> list[str]:
        return [f"{self.cli}{self.first + i}" for i in range(self.count)]


@dataclass(frozen=True)
class ModelSpec:
    model: str
    category: str            # router | switch | firewall | ac | ap | terminal | infra
    groups: tuple[IfaceGroup, ...]
    base: int = 0
    console: bool = True     # 有 console 口 => 分配 com_port
    has_system_mac: bool = True
    has_poe: bool = False
    verified: bool = True    # False 表示编号未在真机核对

    @property
    def port_count(self) -> int:
        return sum(g.count for g in self.groups)


def _g(sztype: str, name: str, count: int, first: int, cli: str | None = None) -> IfaceGroup:
    if cli is None:
        cli = _default_cli(sztype, name)
    return IfaceGroup(sztype, name, count, first, cli)


def _default_cli(sztype: str, name: str) -> str:
    if sztype == "Serial" or name == "Serial":
        return "Serial0/0/"
    if name == "GE" or sztype == "GE":
        return "GigabitEthernet0/0/"
    return "Ethernet0/0/"


# ───────────────────────────── 机型目录 ─────────────────────────────
# fmt: off
_SPECS: list[ModelSpec] = [
    # ── 交换机 ──
    ModelSpec("S5700", "switch", (_g("Ethernet", "GE", 24, 1),), base=1),
    # 22 个百兆在前、2 个千兆在后：Ethernet0/0/1..22 占索引 0..21，GE0/0/1..2 占 22..23
    ModelSpec("S3700", "switch", (_g("Ethernet", "Ethernet", 22, 1),
                                  _g("Ethernet", "GE", 2, 1)), base=1),
    # 其余为 EnspTopo 独有，编号未核对
    ModelSpec("HUB", "switch", (_g("Ethernet", "Ethernet", 16, 1),), base=1, verified=False),
    ModelSpec("CE6800", "switch", tuple(_g("Ethernet", "GE", 1, i) for i in range(20)),
              base=1, verified=False),
    ModelSpec("CE12800", "switch", tuple(_g("Ethernet", "GE", 1, i) for i in range(10)),
              base=1, verified=False),

    # ── 路由器 ──
    # GE0/0/0 单成一档，GE0/0/1..2 另起一档；合并会导致连线全错位
    ModelSpec("AR2220", "router", (_g("Ethernet", "GE", 1, 0),
                                   _g("Ethernet", "GE", 2, 1)), base=0),
    # 实测 eNSP 1.3.00.200T：AR2240 是 SRU40 单板，只有 GE0/0/0..2 三个口。
    # dsh-ensp 表里写 4 个，在该版本不符 —— 以 display interface brief 为准。
    ModelSpec("AR2240", "router", (_g("Ethernet", "GE", 3, 0),), base=0),
    ModelSpec("AR1220", "router", (_g("Ethernet", "GE", 2, 0),
                                   _g("Ethernet", "Ethernet", 8, 0)), base=0),
    ModelSpec("AR3260", "router", (_g("Ethernet", "GE", 1, 0),
                                   _g("Ethernet", "GE", 2, 1)), base=0, verified=False),
    ModelSpec("AR201", "router", (_g("Ethernet", "Ethernet", 8, 0),
                                  _g("Ethernet", "Ethernet", 1, 0)), base=0, verified=False),
    # 实测（eNSP 1.3.00.200T，`display interface brief`）：只有 GE0/0/0..2，
    # 没有 Ethernet 口也没有 Serial 口。dsh-ensp 表里的 2+4+4 在这版不成立。
    ModelSpec("Router", "router", (_g("Ethernet", "GE", 3, 0),), base=0),
    ModelSpec("NE40E", "router", tuple(_g("Ethernet", "GE", 1, i) for i in range(10)),
              base=1, verified=False),

    # ── 防火墙：文件存 GE，CLI 是 GigabitEthernet1/0/x ──
    ModelSpec("USG5500", "firewall", (_g("Ethernet", "GE", 9, 0, "GigabitEthernet0/0/"),), base=0),
    ModelSpec("USG6000V", "firewall", (_g("Ethernet", "GE", 9, 0, "GigabitEthernet0/0/"),), base=0),

    # ── 无线 ──
    ModelSpec("AC6005", "ac", (_g("Ethernet", "GE", 8, 1),), base=1),
    ModelSpec("AC6605", "ac", (_g("Ethernet", "GE", 24, 1),), base=1, verified=False),
    ModelSpec("AP6050", "ap", (_g("Ethernet", "GE", 2, 1),), base=1),
    ModelSpec("AP4050", "ap", (_g("Ethernet", "GE", 2, 1),), base=1, verified=False),
    ModelSpec("AP2050", "ap", (_g("Ethernet", "GE", 1, 1),), base=1, verified=False),
    ModelSpec("AP3030", "ap", (_g("Ethernet", "GE", 1, 1),), base=1, verified=False),
    ModelSpec("AP4030", "ap", (_g("Ethernet", "GE", 2, 1),), base=1, verified=False),
    ModelSpec("AP5030", "ap", (_g("Ethernet", "GE", 2, 1),), base=1, verified=False),
    ModelSpec("AP7030", "ap", (_g("Ethernet", "GE", 2, 1),), base=1, verified=False),
    ModelSpec("AP7050", "ap", (_g("Ethernet", "GE", 2, 1),), base=1, verified=False),
    ModelSpec("AP8030", "ap", (_g("Ethernet", "GE", 3, 1),), base=1, verified=False),
    ModelSpec("AP8130", "ap", (_g("Ethernet", "GE", 3, 1),), base=1, verified=False),
    ModelSpec("AP9131", "ap", (_g("Ethernet", "GE", 2, 1),), base=1, verified=False),
    ModelSpec("AD9430", "ap", (_g("Ethernet", "GE", 28, 1),), base=1, verified=False),
    ModelSpec("R250D", "ap", (_g("Ethernet", "GE", 1, 1),), base=1, verified=False),

    # ── 终端：PC/Server 文件存 GE，CLI 是 Ethernet0/0/1 ──
    ModelSpec("PC", "terminal", (_g("Ethernet", "GE", 1, 1, "Ethernet0/0/"),),
              base=1, console=False),
    ModelSpec("Server", "terminal", (_g("Ethernet", "GE", 1, 1, "Ethernet0/0/"),),
              base=1, console=False),
    ModelSpec("Client", "terminal", (_g("Ethernet", "Ethernet", 1, 0, "Ethernet0/0/"),),
              base=0, console=False),
    ModelSpec("Laptop", "terminal", (_g("Ethernet", "Ethernet", 1, 1, "Ethernet0/0/"),),
              base=1, console=False),
    ModelSpec("MCS", "terminal", (_g("Ethernet", "Ethernet", 1, 0, "Ethernet0/0/"),),
              base=0, console=False, verified=False),
    ModelSpec("Cellphone", "terminal", (), console=False, verified=False),
    ModelSpec("STA", "terminal", (), console=False),

    # ── 基础设施 ──
    ModelSpec("Cloud", "infra", (_g("Ethernet", "Ethernet", 3, 0),), base=0, console=False),
    ModelSpec("FRSW", "infra", (_g("Serial", "Serial", 16, 0),), base=0, verified=False),
]
# fmt: on

MODELS: dict[str, ModelSpec] = {s.model: s for s in _SPECS}


# ───────────────────────────── 查询 API ─────────────────────────────
def get_spec(model: str) -> ModelSpec:
    try:
        return MODELS[model]
    except KeyError:
        raise KeyError(
            f"未知机型 {model!r}。可用：{', '.join(sorted(MODELS))}"
        ) from None


def ports_of(model: str) -> list[str]:
    """按扁平索引顺序返回全部 VRP 接口名。"""
    spec = get_spec(model)
    out: list[str] = []
    for g in spec.groups:
        out.extend(g.flat_ports())
    return out


def port_of(model: str, index: int) -> str | None:
    """扁平索引 → VRP 接口名。越界返回 None。"""
    if index < 0:
        return None
    remaining = index
    for g in get_spec(model).groups:
        if remaining < g.count:
            return f"{g.cli}{g.first + remaining}"
        remaining -= g.count
    return None


def index_of(model: str, port: str) -> int | None:
    """VRP 接口名 → 扁平索引。不属于该机型返回 None。

    按组顺序扫描：前缀匹配后校验编号落在该组区间内，避免
    `GigabitEthernet0/0/1` 在 AR2220 上误判进第一组（该组只有一个口）。
    """
    offset = 0
    for g in get_spec(model).groups:
        if port.startswith(g.cli):
            tail = port[len(g.cli):]
            if tail.isascii() and tail.isdigit() and len(tail) <= 6 and (tail == '0' or not tail.startswith('0')):
                n = int(tail) - g.first
                if 0 <= n < g.count:
                    return offset + n
        offset += g.count
    return None


def check_port(model: str, port: str) -> str:
    """校验接口名合法，返回规范化结果；不合法抛 ValueError 并列出可用端口。"""
    if index_of(model, port) is None:
        available = ports_of(model)
        preview = ", ".join(available[:6])
        if len(available) > 6:
            preview += f" … 共 {len(available)} 个"
        raise ValueError(f"{model} 上没有接口 {port!r}（可用：{preview}）")
    return port


def list_models(category: str = "") -> list[str]:
    return sorted(
        s.model for s in _SPECS if not category or s.category == category
    )
