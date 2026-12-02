# ensp-forge

把**一份网络规划**编译成一套能直接打开的 eNSP 工程：拓扑文件、每台设备的配置命令、IP/VLAN 规划表、拓扑图、验收用例。

不做"画完图再反推配置"。拓扑图不携带意图，从图里猜 VLAN 和路由策略必然出错。这里方向是反的：**规划是唯一的真源，所有产物都是它的函数**。

```
planning.json ──┬──> .topo          工程文件，可直接打开
                ├──> configs/*.cfg  每设备 VRP 命令，下发后 save
                ├──> 规划表.xlsx     IP/VLAN/设备/链路/端口
                ├──> 拓扑图.drawio   带图例，可再编辑
                └──> 验收用例        跨 VLAN / 站点互通 / OSPF / 出口
```

改一处网段，五份产物同时变。评分表里"设备命名与地址规划表一一对应""地址无冲突"这两条，靠人肉核对几乎必错，靠这个不会错。

## 快速开始

```bash
pip install -e .
forge validate examples/a1_chain_restaurant.json   # 只检查
forge build    examples/a1_chain_restaurant.json -o out/a1
forge models                                       # 看机型表
forge ports AR2220                                 # 看某机型接口与扁平索引
```

在装了 eNSP 的 Windows 上，工程打开、设备启动后：

```bash
forge provision out/a1 --jobs 6        # 逐台灌配置并 save
forge accept examples/a1_chain_restaurant.json --topo out/a1/xxx.topo
```

## 它解决的具体问题

### 1. `.topo` 的三个静默失败

eNSP 打开工程失败时**不报错**，只给你一张白画布。三种成因，症状完全一样：

| 成因 | 现象 |
|---|---|
| 接口分组与机型不符 | 整体白屏。AR2220 的 `GE count=1` + `GE count=2` 写成一组 `count=3` 不会展开成 0/1/2 |
| 连线锚点漂出图标包围盒 | 白屏。`<lines>` 整块被丢弃 |
| 扁平索引越界或起始基准算错 | 设备在、线没了，或线接到隔壁口 |

`lib/models.py` 里的接口表把三件事同时做对：**分组边界**、**每组起始编号**（第一组从 0 起、第二组从 1 起，不是统一 base）、**CLI 前缀覆盖**（防火墙在文件里存 `GE`，命令行是 `GigabitEthernet1/0/x`；PC 存 `GE`，命令行是 `Ethernet0/0/1`）。

锚点公式：`src` 取 `(x+70.2, y+27)`，`dst` 取 `(x-16.2, y+27)`。纵向中心是 `y+27` 而不是 `y+43` —— 图标包围盒不居中于 `(cx, cy)`。

### 2. `encoding="UNICODE"` 不是编码

`.topo` 的 XML 声明写着 `encoding="UNICODE"`，实际字节是 UTF-8。任何标准解析器读到这个声明会直接抛 `LookupError: unknown encoding: UNICODE`。读文件时必须先把声明改掉：

```python
text = Path(path).read_text(encoding="utf-8")
text = re.sub(r'encoding="[^"]*"', 'encoding="utf-8"', text, count=1)
root = ET.fromstring(text)
```

### 3. 下发不是"把命令粘过去"

`forge provision` 处理了六个会让整批配置中断的细节：

1. `!` / `#` 开头是注释，不能发给设备
2. 当前视图只看提示符，不数命令条数 —— 一条被拒计数就错位
3. `already exists` 类是幂等报错，不算失败
4. 命令间视图可能漂移，每条前重新校准
5. 脚本自带的 `system-view` / `return` 与当前视图重复时跳过
6. `save` 要处理 `[Y/N]` 和可能出现的文件名二次确认

单台设备内 fail-fast，设备之间并行。连锁失败比漏配更难查。

## 规划文件

严格模式：未知字段直接报错，避免拼错字段名后静默失效。

```jsonc
{
  "name": "A1 连锁餐饮企业园区网",
  "scenario": "A1",
  "vlans": [
    { "id": 10, "name": "收银", "dept": "前台", "purpose": "POS 收银", "isolated": true }
  ],
  "sites": [
    { "code": "HQ", "name": "总部",
      "vlans": { "10": "192.168.10.0/24", "20": "192.168.20.0/24" } }
  ],
  "devices": [
    { "name": "HQ-Core", "model": "S5700", "role": "core", "site": "HQ",
      "pos": [520, 240],
      "svis": [
        { "vlan": 10, "ip": "192.168.10.254/24", "site": "HQ", "dhcp": true }
      ],
      "ospf": { "process": 1, "router_id": "1.1.1.1",
                "areas": [{ "area": "0.0.0.0", "networks": ["10.1.0.0/30"] }] },
      "acls": [{ "number": 3000, "rules": [
        { "action": "deny", "source": "192.168.30.0/24", "destination": "192.168.10.0/24" },
        { "action": "permit", "source": "any", "destination": "any" }
      ]}],
      "acl_applies": [{ "acl": 3000, "interface": "Vlanif30", "direction": "inbound" }]
    }
  ],
  "links": [
    { "a": "HQ-Core", "a_port": "GigabitEthernet0/0/24",
      "b": "HQ-AR1", "b_port": "GigabitEthernet0/0/0" }
  ]
}
```

设备上的 `role` 决定生成哪些配置段：

| role | 生成内容 |
|---|---|
| `core` / `gateway` | VLAN 网关、DHCP、OSPF、ACL |
| `access` | 二层端口、Trunk 上行 |
| `edge` | 出口、NAT、缺省路由 |
| `branch` | 单臂路由子接口、DHCP |
| `isp` | 纯路由，不参与内网 OSPF |
| `server` / `pc` | 只出配置说明，不入 .cfg |

`validate` 除了查重名、网段重叠、端口越界，还会统计八项必做覆盖度，缺哪项直接告诉你。

## 验收用例从哪来

`forge accept` 从规划里推，不手写。A1 场景推出 24 条：

- **跨 VLAN 路由** 15 条 —— 总部核心 6 个 SVI 两两互 ping
- **站点互通** 2 条 —— 总部核心 ping 两个分店的子接口网关
- **出口 NAT** 1 条 —— 出口路由器 ping 外网服务器
- **OSPF 邻居** 4 条 —— 每台跑 OSPF 的设备查 `Full` 状态
- **手工 2 条** —— ACL 拦截效果、终端侧 ping 截图（eNSP 的 PC 没有 console 口，只能点开看）

判断依据全部来自结构特征：有 SVI 就是网关、有子接口就是单臂路由、有 NAT 就是出口。不看 `role` —— 那是给人看的自由文本，写什么都行。

## 选做项

`telnet: true` 打开后自动生成 `telnet server enable` + vty 0-4 + privilege 15。四台接入交换机都带管理 SVI（VLAN 99）和默认路由，可以从总部直连登录，对应选做项「设备远程管理 +2」。

## 目录

```
ensp_forge/
  lib/models.py       机型接口表（43 机型）+ 扁平索引双向换算
  lib/serializer.py   .topo XML 序列化
  lib/vrp.py          VRP 命令缩进栈 + 地址计算
  spec/               planning.json 模型、加载、校验
  compiler/topo.py    planning → .topo
  compiler/config.py  planning → 每设备 VRP
  compiler/xlsx.py    规划表
  compiler/drawio.py  拓扑图
  driver/console.py   telnet 会话（IAC / 分页 / 提示符）
  driver/provision.py 配置下发
  driver/acceptance.py 验收断言
```

`compiler/` 是纯函数，macOS 上离线就能跑，30 个单元测试覆盖。只有 `driver/` 需要 eNSP 和 Windows。

## 还没验证的

- `.topo` 能否被 eNSP 真正打开（`RenderOptions` 里 `include_system_mac` / `include_poe` / `bootmode` 三个开关就是留给这一轮试错用的）
- `com_port` 从 2000 起递增是否被 eNSP 接受
- AR2240 实际接口数（表里按 4 个 GE 处理，来源与其他机型不同）
- `driver/` 三个模块只做了离线单测，没连过真设备

## 许可

MIT。接口表的编号规则与下发流程参考了 [dsh-ensp](https://github.com/lizi600jin/dsh-ensp)（GPL-3.0）的设计思路，本仓库为独立实现。
