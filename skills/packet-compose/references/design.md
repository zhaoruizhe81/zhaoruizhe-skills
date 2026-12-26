# 部门规划与 IOS 配置

在 [校园样例](../examples/campus/plan.json) 里，`design` 负责分配网段、网关、端口和设备，`design.isolation` 定义策略，顶层 `flows` 单独写验收用例。改动或删掉用例不会改变接线、地址或 ACL。已有明确设备、端口和路由表时，可直接按 [WAN 样例](../examples/wan/plan.json) 写 `devices` 和 `links`。

在仓库根目录使用已安装项目依赖的 Python 环境。`expand` 会给出实际端口、运行配置、启动配置、推导记录 `decisions` 和原有用例。下列命令只读规划。

```bash
PYTHONPATH=scripts python3 -B -m pkt_compose lint examples/campus/plan.json
PYTHONPATH=scripts python3 -B -m pkt_compose expand examples/campus/plan.json
PYTHONPATH=scripts python3 -B -m pkt_compose simulate examples/campus/plan.json --flow probe-web-deny
PYTHONPATH=scripts python3 -B -m pkt_compose simulate examples/wan/plan.json
PYTHONPATH=scripts python3 -B -m pkt_compose simulate examples/ios-routing/plan.json --flow dynamic-route
python3 -B -m pytest -q -p no:cacheprovider scripts/test_design.py
```

## 从人数到拓扑

一份只给部门容量和部署数量的输入如下。两个部门共规划 72 个终端地址，实际放置 5 台 PC。省略两个 `sample` 时会部署全部 72 台，并按端口数加接入交换机。

```json
{
  "schema": 1, "id": "branch", "target": "8.2.0",
  "design": {
    "sites": [{
      "id": "East", "network": "10.12.0.0/24",
      "departments": [
        {"id": "Lab", "people": 48, "sample": 3},
        {"id": "Admin", "people": 24, "sample": 2, "vlan": 20, "network": "10.12.0.96/27"}
      ]
    }],
    "isolation": [{"src": "Lab", "dst": "Admin", "protocol": "tcp", "port": 80}]
  }
}
```

### 输入字段

对象仅接受列出的字段。JSON 布尔值和整数严格区分。网段用包含前缀长度的网络地址，接口用主机地址和前缀长度，网关与 DNS 使用无前缀地址。设备和链路的 ID 分别全局唯一，引用时区分大小写。生成的 ID 也须符合顶层规划的长度和字符约束。跨站点的部门 ID 须唯一，部门 ID 同时用作 VLAN 名称，建议用字母开头的短标识，最长 32 个字符。

| 位置 | 支持字段和含义 |
| --- | --- |
| 顶层 | `schema` 固定 `1`，`id`、`target` 必填，目标版本为 `8.2.0` 或 `9.0.1`。可写 `design`、`devices`、`links`、`flows`、`layout`、`notes`、`decisions`。`layout` 取 `layered`、`star`、`sites`、`vlan`。`notes[]` 给 `x`、`y`、`text`。`decisions[]` 是字符串。 |
| `design` | `sites` 为非空数组，`isolation` 为可选数组。允许顶层另加设备和链路，保留给出的内容与顺序。各站点独立生成，站点间链路、接口与路由须显式写明。 |
| `sites[]` | 必填 `id`、IPv4 地址空间 `network`、非空 `departments` 数组。可选 `router`、`switch` 两个设备对象。站点地址空间互不重叠。 |
| `departments[]` | 必填 `id`、人数 `people`。可选 `sample`、`hosts`、`network`、`gateway`、`vlan`、`dhcp`、`dns`。`people` 按每人一个端点计容量，含显式服务器等设备。`sample` 默认等于 `people`，允许 1 至 `people`。`hosts[]` 最多 `sample` 项，缺少的端点用 PC 补齐。 |
| `router`、`switch`、`hosts[]` 共用 | 均可写 `id`、`name`、`model`、`x`、`y`、`locked`、`power`、`port`。坐标成对给出，锁定时必填。`port` 在路由器和汇聚交换机上各指本机上联口，在终端上指其要占用的**汇聚交换机接入口**。设备 `site` 和终端 `vlan` 从所属地点和部门生成。 |
| `router` 另可写 | `modules`、`interfaces`、`extra_ios`、`routes`、`rip`、`ospf`、`eigrp`、`ipv6_routing`、`acls`、`nat`。默认 2811，ID 为站点 ID 加 `-R`。用 `interfaces` 配置站点间等额外接口，规划器会保留相应父口及 IPv4 网段。 |
| `switch` 另可写 | `interfaces`、`extra_ios`。默认 2950-24，ID 为站点 ID 加 `-SW`。手工配置的接口预先保留，和自动上联口、端口绑定分开。 |
| `hosts[]` 另可写 | `nic` 指终端有线端口。`ip` 可取 `dhcp`、`auto`（自动选择固定地址）或显式 IPv4 CIDR。`dns` 选填，动态终端使用部门地址池的 DNS。可写 `services`、`ipv6`、`gateway6`，详见[服务字段](services.md)。默认 `PC-PT`，还可选 `Laptop-PT`、`Server-PT`。ID 默认由部门 ID、短横线和从 1 起的序号组成。 |
| `isolation[]` | `src`、`dst` 是两个不同的部门 ID，`protocol` 默认 `ip`，还可取 `tcp`、`udp`、`icmp`。可选 `port` 仅适用于 TCP/UDP 目的端口。相同源部门的规则按声明顺序合并，绑定源网关子接口入站，末尾 `permit ip any any`。 |

### 分配规则与边界

1. 保留站点内手工路由接口网段、指定的部门网段和主机固定 CIDR。相同部门的显式前缀必须相同。单独指定网关时，以人数所需最小前缀推导网段。若该网关恰在网络号或广播地址上，需显式选用能容纳它的前缀。
2. 每个部门至少留出网络号、广播地址、一个网关及 `people` 个终端。按需求从大到小分配连续、对齐的最小子网，同等需求按输入顺序，优先最低可用地址。网关默认使用最低未绑定主机地址。`auto` 按主机顺序分配剩余低地址，跳过所有显式绑定。
3. 部门 VLAN 范围 2 至 1001。先保留指定值，再按 10、20 至 1000 的顺序分配，耗尽后按升序使用其余值。每个站点用一个路由器以太网父口，每个 VLAN 对应一个 `dot1q` 子接口。汇聚和接入交换机的 Trunk 放行本站点部门 VLAN。
4. 预留顶层链路端点、手工配置接口和 `hosts[].port` 后，再按型号端口表分配上联及接入端口。仅使用铜缆网口。汇聚口不足时加一层同型号接入交换机，ID 加 `-2`、`-3` 等。以 2950-24 为例，单交换机有 23 个终端口，每加一台净增 22 个口，未额外保留端口时最多部署 529 台终端。超出容量会报错，`sample` 可缩小实际部署数量。
5. `dhcp` 默认开启，所有 `people` 均已绑定固定地址或 `auto` 时默认关闭。显式开启时至少预留一个可租地址。未指定 `ip` 的主机随部门配置选择 `dhcp` 或 `auto`。每个开启的部门有一个 `VLAN编号` 地址池，合并排除网关和全部静态地址。`decisions` 记录分配结果，实际租约留待 PT 运行时采集。

`isolation` 只控制匹配源和目的网段的 IPv4 报文，属于无状态过滤。反向发起的会话也可能因回包被拦而失败。需要两个方向都过滤时显式写两条策略。跨站点还需配置可达路由。IPv6、PPP 认证、动态路由重分发和复杂策略请按实际设备另行核对。

## 设备级规划和 IOS 字段

顶层 `devices[]` 通用字段为 `id`、`name`、`model`、`site`、`vlan`、`x`、`y`、`locked`、`power`、`modules`。模块项需 `model`、整数 `slot`。终端相关字段为 `ip`、`gateway`、`dns`、`ipv6`、`gateway6`、`services`、`wireless`。设备级 `ip` 用 `dhcp` 或 CIDR，`auto` 只在高层 `hosts[]` 中有效。`kind` 和 `ports` 由模板解析，手动给出时必须一致。

`links[]` 需 `id`、`a`、`b`，端点形如 `R1:Serial0/0/0`。可填 `type`（`straight`、`cross`、`serial`）、串行 `dce` 设备 ID 与 `clock` 时钟速率、布尔 `down` 故障标记。`flows[]` 需 `id`、`src`、`dst`、`protocol`、`expect`，可填 `port`、`family`。源为设备 ID，目的为设备 ID 或 IP。协议取 `icmp`、`icmp6`、`tcp`、`udp`、`http`、`dns`、`ftp`，预期取 `allow` 或 `deny`。

完整运行配置 `ios` 为逐行字符串数组，与下表 13 个结构化字段互斥。可单独给出 `startup`，默认取运行配置副本。`plan.expand()` 会把结构化字段编译为 `ios`，再给 DCE 接口加 `clock rate`。完整配置由使用者负责保留主机名、必要的物理接口、闲置口清理和 `end`。

| 结构化字段 | 取值与生成规则 |
| --- | --- |
| `interfaces` | 以完整名称为键的对象，支持模板物理口、路由器以太网子接口如 `FastEthernet0/0.10`、交换机 `Vlan10`、路由器及三层交换机 `Loopback0`。见下表。 |
| `vlans` | 交换机数组，每项必须有 `id`，可选唯一 `name`，最多 32 个字符。VLAN 范围 1 至 4094，跳过 1002 至 1005，默认 VLAN 1 不改名。省略时从 Access、Trunk 和 SVI 推导，显式提供后引用的非默认 VLAN 均须声明。扩展 VLAN 仍需确认目标设备和版本支持。 |
| `ip_routing` | 布尔值。路由器默认开启，三层交换机须显式开启才能在 IPv4 网段之间转发。 |
| `ipv6_routing` | 布尔值。路由器或三层交换机配了 IPv6 接口地址时默认开启，生成 `ipv6 unicast-routing`。 |
| `default_gateway` | 关闭 IPv4 路由时使用的管理网关，开启路由时用 `routes` 给 `0.0.0.0/0`。 |
| `dhcp[]` | 每项需要 `name`、`network`、`gateway`，可选单个 `dns` 和 `exclude`。排除项是含两端的 IPv4 字符串对，例如 `[["10.1.0.1","10.1.0.10"]]`。自动补排网关。手写设备级规划时还应显式排除池内固定地址。池网段、排除范围各自不得重叠。 |
| `routes[]` | 每项需要 `network` 及 `via`、`interface` 中至少一个。按网段选择 IPv4 或 IPv6，下一跳必须同族，链路本地 IPv6 下一跳还需出接口。出接口和路由协议的 `passive` 都须引用三层接口。可选 `distance` 为 1 至 254。 |
| `rip` | `networks` 为非空 IPv4 CIDR 数组，可选 `passive` 完整接口名数组。编译为 RIPv2、`no auto-summary`，按 IOS 主类网络合并重复声明。例如 `10.2.0.0/24` 生成 `network 10.0.0.0`，还会选中同主类的其他接口。 |
| `ospf` | IPv4 OSPF，必填 `process`（1 至 65535）与非空 `networks` 数组。每项含 `network` 和整数 `area`（0 至 4294967295）。可选 `router_id` 和 `passive`。 |
| `eigrp` | IPv4 经典模式，必填 `asn`（1 至 65535）及非空 `networks` IPv4 CIDR 数组，可选 `router_id`、`passive`。生成通配掩码和 `no auto-summary`。 |
| `acls[]` | 每项需 `name`、非空 `rules`，可选 `type`，默认 `extended`，还可为 `standard`。命名列表以字母开头。编号用字符串，标准列表允许 1 至 99 或 1300 至 1999，扩展列表允许 100 至 199 或 2000 至 2699。 |
| `nat` | IPv4 路由器的 `static[]`、`forwards[]`、`overload`，至少一条规则。接口需成对标明 `inside` 和 `outside` 角色并有地址。规则字段见下文。 |
| `extra_ios` | 逐行补充命令，按顺序插在 `end` 前，保留子命令前导空格。每项单行，不加入 `exit`、`end`、接口块、主机名或 DCE 时钟。扩展命令的 IOS 语义和设备支持情况需另验。 |

### 接口子字段

| 字段 | 含义 |
| --- | --- |
| `description`、`shutdown`、`extra_ios` | 单行描述、布尔关口、接口内补充命令数组。接口子命令统一缩进一个空格。路由器未配地址的物理口输出 `no ip address`，未接线且无配置和子接口的口默认 `shutdown`。已接线或已配置的接口默认 `no shutdown`。 |
| `ip`、`ipv6` | 分别填写单个主机 CIDR。同一设备的同族接口网段须互不重叠。IPv4 输出点分掩码，IPv6 输出前缀长度。 |
| `access`、`portfast` | 前者为 VLAN 整数，后者为布尔值，只有 Access 口可以启用 PortFast。 |
| `trunk`、`native` | 前者为允许的 VLAN 整数数组，必须非空且无重复。后者可选，须在允许列表中。和 `access` 互斥。 |
| `routed` | 三层交换机物理口设为 `true` 时生成 `no switchport`。此口与 Access、Trunk 互斥。SVI 直接写 `Vlan编号`。 |
| `dot1q` | 路由器以太网子接口的 VLAN 标签，同一父口上须唯一。父口须真实存在。 |
| `helper` | IPv4 DHCP 中继服务器地址。用于已开启路由、具有 IPv4 地址的客户端侧三层接口。 |
| `encapsulation` | 仅串口可写 `ppp` 或 `hdlc`，对端须匹配。时钟写在链路中。 |
| `acl_in`、`acl_out` | 引用本机已定义的 IPv4 ACL 名称或编号字符串，分别生成 `ip access-group 名称 in`、`ip access-group 名称 out`。 |
| `nat` | 路由器接口角色 `inside` 或 `outside`。 |

### 规则顺序与地址转换

标准 ACL 的 `rules[]` 含 `action`（`permit`、`deny`）和 `src`。扩展 ACL 还要给 `protocol`（`ip`、`icmp`、`tcp`、`udp`）和 `dst`。可选 `port` 为 TCP/UDP 目的端口，范围 1 至 65535。源和目的可取 `any`、单个 IPv4 或网络 CIDR。规则顺序原样保留，首条匹配生效，手写 ACL 末尾有隐式拒绝。编译器不自动移动宽泛的放行规则。

| NAT 项 | 必填字段 | 用途 |
| --- | --- | --- |
| `static[]` | `inside`、`outside` | 内部本地 IPv4 与外部可见 IPv4 一对一映射。 |
| `forwards[]` | `protocol`、`inside`、`inside_port`、`outside`、`outside_port` | TCP 或 UDP 端口映射。协议写小写 `tcp`、`udp`，端口范围 1 至 65535。相同侧的地址、协议、端口组合须唯一，整地址映射也会占用该地址。 |
| `overload` | `acl`、`interface` | 根据 ACL 选择待转换流量，复用指定 `outside` 接口地址。 |

例如 WAN 的 `192.0.2.3:8080` 映射到 `172.16.47.10:80`。从 `EastPC` 访问端口 8080，核对实际页面，再访问 8081 作未映射对照。从 `PrivateWeb` 向 `EastPC` 发起 ping，查看 `show ip nat translations`。仅有 TCP 可转发的结论尚缺首页内容证据。

## 复查依据

| 样例和目标版本 | 定向离线检查 | 故障和实机对照 |
| --- | --- | --- |
| [basic-lan](../examples/basic-lan/plan.json) 8.2.0 | 2811 闲置口清理、2950 三个 Access 口、DHCP 排除 `.1` 至 `.99` | 首开、保存退出再开、断电恢复均取得 `192.168.47.100/24`。收敛后到 `.1`、`.12` 均 4/4。 |
| [campus](../examples/campus/plan.json) 8.2.0 | 单臂路由，5 项动态用例补入实测租约后共 8 项符合预期。反转规则、换方向、错绑接口均会使隔离失效。 | 三部门分别取到 `.3`、`.67`、`.98`，跨 VLAN 成功。同一网页员工可访问，访客超时，入口 ACL 拒绝计数从 12 增至 24。拔掉 Trunk 时，`probe-web-deny` 缺乏 ACL 命中依据，比对失败。 |
| [wan](../examples/wan/plan.json) 8.2.0 | 两台 2811 均在槽 0 安装 WIC-2T。单侧换 HDLC、错 OSPF 区域、重复标识、删 IPv6 回程或换映射端口各有故障对照。 | PPP 链路上 OSPF 邻居为 FULL，双栈 ping 通过。NAT 表显示 ICMP 地址复用和 TCP 映射，同地址 8080 显示网页、8081 超时。 |
| [ios-routing](../examples/ios-routing/plan.json) 9.0.1 | 3560 的 SVI 和路由口、远端 DHCP 中继、静态默认路由、RIPv2 与 EIGRP。LabPC 到 RemotePC 放行，2 项动态用例等待租约。 | Branch 上撤掉 RIP 会失去回程，撤掉 EIGRP 会失去去程。待验 OfficePC 的中继租约、`show ip protocols`、路由表与两个 VLAN 间转发。 |

校园三个网段分别是 `10.47.0.0/26`、`10.47.0.64/27`、`10.47.0.96/28`。StaffPC 应取 `.3` 至 `.62`，网关 `.1`。GuestPC 应取 `.67` 至 `.94`，网关 `.65`。OpsPC 应取 `.98` 至 `.110` 且排除 Web 的 `.100`，网关 `.97`。先核对三台动态终端的网关 ping，再比较 StaffPC 和 GuestPC 对 `http://10.47.0.100` 的访问，确认 StaffPC 读到 `Campus Ops`，GuestPC 的报文命中拒绝规则。单独超时不足以确认隔离。

测试见 [test_design.py](../scripts/test_design.py)。这些检查使用内存中的规划和生成的 IOS，覆盖故障注入与正常对照。原生生成与独立回读、目标版本首次打开、保存重开和断电后的结果分别留证。无实测租约时保留 `UNKNOWN`，参见[推演流程](simulation.md)。

模块接口从 `pkt_compose.design` 导入。`design(raw)` 复制输入，展开高层部分并返回可继续交给 `plan.expand` 的设备级字典。`IOS_KEYS` 为 13 个结构化设备字段的集合。`compile_ios(device, used)` 以模板 `kind`、`ports` 和已接线物理口全名数组为依据，返回逐行运行配置。顶层引用、完整 `ios`、时钟和启动配置由 `plan.expand` 统一处理，服务字段由 `services.validate` 检查。
