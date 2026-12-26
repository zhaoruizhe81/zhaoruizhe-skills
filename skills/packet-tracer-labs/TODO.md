# Packet Tracer 工程工具链开发清单

以 [项目目标](GOAL.md) 为准。每项工作都要能说明它解决了哪条实验需求、影响哪个工程文件、用什么结果证明有效。新增功能先归入下列阶段，无法对应交付结果的想法暂缓。

**2026-12-26 · P1 7/7，P2 3/3，P3 4/4，P4 3/3，P5 6/6。** 统一入口为 `pkt-compose`，见 [SKILL.md](SKILL.md)、[工程命令](references/compose.md)和[实机流程](references/live.md)。勾选表示完成该阶段列出的能力和检查。Windows 实测限于英文 PT 8.2.0.0162，PT 9.0.1.0858 仅离线。逐版本记录见[样例表](references/compose.md#版本记录)。开发机证据索引为 `out/compose/实机验收.md` 和 `out/p5/验收.md`。

本轮回归 **150/150** 通过，12 份官方样本零错误，其中 4 份仍有 11 条警告。七份新建样例的严格检查均为零错误、零警告。独立安装版重放 6 份 Windows 采集包、13 轮记录，按轮次累计通过 32 项，另有 4 项应用端口检查为 `UNKNOWN`。详见开发机 `out/p5/regression.log`、`out/p5/replay-captures.log` 和 `out/p5/check-release.log`。

## 现有基础

- [x] `pkt_topology.py`、`pkt_lint.py` 可解析设备、模块、接口、链路和部分 IOS 配置，检查结构及配置问题。
- [x] `pkt_edit.py`、`pkt_surgery.py` 支持保留原生结构的局部修改、预演和原子写入。`pkt_guard.py` 可检查工程、拓扑截图和交付目录。
- [x] 已有 [Windows 打开、保存、传输流程](references/pt-gui-automation.md) 和 [回归入口](AGENTS.md)。2026-12-21 基线为 52 项测试、12 份官方样本零错误，其中 4 份有 11 条警告。
- [x] PT 8.2.0 已实测 DHCP 局域网和串口扩展卡两组拓扑。该轮 9.0.1 启动遇到 `qsvg.dll` 验证错误，仅完成静态检查。兼容性结论限于实测组合。

## P1　从一份规划到可复验的原生工程

首个样例用 R1、SW1、Client、Peer 和三条链路。R1 提供网关 `192.168.47.1/24` 和 DHCP，排除 `.1` 至 `.99`，Peer 固定为 `.12`，Client 动态取址。要求 Client 能访问网关和 Peer，重开后仍成立。

- [x] **P1.1 先写样例和预期。** [规划](examples/basic-lan/plan.json)固定设备、链路和用例 ID，独立声明地址池、通信方向与协议。[说明](examples/basic-lan/README.md)给出各轮复验条件。
- [x] **P1.2 建立统一入口。** [可安装的 CLI](pyproject.toml)提供 `selfcheck`、JSON 输出和退出码。旧脚本可独立使用。已从仓库外自检和构建。
- [x] **P1.3 校验和展开规划。** [格式 1](references/compose.md#规划格式)检查未知字段、重复 ID、地址冲突、端口复用和缺失引用。`expand` 导出设备、端口、地址与推导依据。
- [x] **P1.4 查询设备能力。** [设备库](scripts/pkt_compose/catalog.py)按版本、机型和槽位查询 `models`、`modules`、`ports`，区分模板、原生参照、编解码往返和实机证据。14 个型号支持生成，7 个型号有本轮 8.2.0 运行记录。
- [x] **P1.5 生成工程。** `build` 输出 `.pkt`、展开规划、地址表和逐设备配置，清理旧地址，写入线型、终端、DHCP、运行及启动配置。七份样例[重复构建测试](scripts/test_compose.py)对照配置、接线和布局。
- [x] **P1.6 独立回读。** [verify](scripts/pkt_compose/verify.py)从磁盘解码，对照端点、物理口、地址、DHCP 和两份配置。集成测试注入 Peer 地址、接线、端口电源和启动配置漂移，核对差异路径、预期和实际值。
- [x] **P1.7 完成首轮实机验证。** Windows PT 8.2.0 打开、保存退出后重开、模拟断电恢复三轮，均六端绿色，Client 获得 `.100/24` 和网关 `.1`。重开初期有超时，收敛后三轮到网关与 Peer 各 4/4。人工核对 `out/compose/evidence/` 中的 `first-both.png`、`reopen-both.png` 和 `cycle-both.png`。自动采证见 P5。

**通过条件**　从干净目录仅凭样例和工具生成工程，无需临时 Python 或上机补配置。静态检查零错零警，实机租约在合法范围内、网关正确，两次目标测试在各轮收敛后均为 4 发 4 收。缺实机证据时保留待验状态。

## P2　已有工程返修与自动布局

- [x] [inspect 和 import](references/native.md)从已有 `.pkt` 提取可编辑规划，标出未知字段、未解析命令和依赖原稿的部分。原稿中没有记录的通信预期留给需求方定义。
- [x] `patch`、`diff` 支持预览差异、按稳定身份修改、另存与回读。保留原容器、未知字段、设备引用、物理视图和串口 DCE。[原稿回归](scripts/test_native.py)覆盖原样复制、幂等、歧义与冲突。
- [x] [layout 和 render](references/layout.md)支持分层、星形、多站点、VLAN 分区、坐标锁定和 SVG、PNG 预览。[布局检查](scripts/test_layout.py)覆盖重叠、交叉、遮挡和画布边界。[扩展卡样例](examples/serial/plan.json)在 8.2.0 保存重开后原生注释和四个绿色端点仍可见，红色串口线未计作故障。

**通过条件**　无改动返修保持原文件字节，重复应用同一补丁不产生新差异。只调布局时配置和接线不变。用 WIC-1ENET 与 WIC-2T 样例复测四个端点可见，串口红色折线不触发故障。

## P3　网络设计与配置编译

- [x] [三部门设计](examples/campus/plan.json)支持部门、人数、站点和网段，展开为设备级规划。允许指定设备、接口、地址和补充 IOS，输出分配结果。见[设计回归](scripts/test_design.py)。
- [x] [协议编译](references/design.md)覆盖 VLAN、Access、Trunk、单臂路由、三层交换、DHCP 中继、静态路由、RIP、OSPF、EIGRP、IPv6 和串口 PPP。8.2.0 已测三部门 DHCP、跨 VLAN、PPP、OSPF 邻居和双栈。[三层交换、中继、RIP 和 EIGRP](examples/ios-routing/plan.json)为 9.0.1 离线生成、回读和故障测试。
- [x] [园区](examples/campus/plan.json)与[双路由](examples/wan/plan.json)分别声明策略和预期，核对 ACL 顺序、方向与接口。8.2.0 以员工和访客访问同一页面对照，复核 ACL 命中。另测 PAT、8080 映射及 8081 未映射对照。
- [x] [服务和无线](references/services.md)按设备和版本列出 Server、WRT、无线终端的 DNS、HTTP、DHCP、FTP 和关联范围。[服务回归](scripts/test_services.py)检查正反例，8.2.0 回存复核默认 FTP 账号权限。

**通过条件**　以三部门网络验证跨 VLAN 转发、动态取址、部门隔离和网页访问。另用双路由及无线样例覆盖串口、协议邻居、地址转换和关联。每项已宣称支持的功能都有正例、反例和版本记录。

## P4　离线推演与故障诊断

- [x] [simulate](references/simulation.md)支持规划和独立 `.pkt`，按物理连接、二层转发、网关、最长前缀匹配与回程逐跳解释。七份样例 32 条用例在两类输入上结论一致。
- [x] [推演回归](scripts/test_simulation.py)覆盖 ACL、NAT、动态路由稳定状态、IPv6 和链路故障。缺少租约、无线关联或命中未支持命令时返回 `UNKNOWN`，指出补验方法。补入 8.2.0 同轮实测租约后，园区 8 项符合预期。
- [x] `matrix` 按方向、地址族和协议生成矩阵。`diagnose` 指出首个可证实的失败点、设备、接口、依据和修复建议。[故障对照](references/simulation.md)包含错误 VLAN、缺回程、ACL 顺序错误和未知命令。断线不计作隔离通过。

**通过条件**　分别注入错误 VLAN、缺回程路由、ACL 顺序错误和未支持命令。前三项能定位原因，最后一项保留未知。对照同一工程的实测结果，记录推演差异。

## P5　Windows 自动验收与交付

**本轮从 8.2.0.0162 开始。** [官方扩展接口](https://tutorials.ptnetacad.net/help/default/ipc.htm)和[同版本接口表](https://github.com/kiskander/pt-mcp-server/blob/main/src/pt_mcp/data/ipc_api_8.2.0.json)只说明有候选方法。每种采集方式单独记实测结果。参考[按源批量执行](https://github.com/gg1i/agenticnet/blob/main/agenticnet/mcp/tools_simulation.py#L383-L409)和[终端控件读取](https://github.com/liyuhengpiggy/packet-tracer-mcp/blob/main/pt_controller.py#L1409-L1438)。

- [x] **采集验证。** 对照 IPC、UIA、剪贴板和截图，正式使用终端 UIA 文本与窗口 PNG。见[版本实测及限制](references/pt-ipc.md#8200162-采集对照)和[人工核对](references/verification.md)。
- [x] `doctor` 检查版本、交互桌面、进程、窗口和弹框。`run` 编排传输、打开、等待、采集、保存、重开与回收。已打开工程会阻止启动，保存和切换前核对本次进程、句柄和完整路径。失败时保留现场。
- [x] `accept` 从规划生成用例并按源、目标、回显和截图复核。[访客隔离](examples/campus/acl-check.json)实测两条对照均 4/4，访客到 Web 为 0/4，`ISO-20` 第 10 条计数增加 4。只有超时的隔离用例仍待验。见[判据](references/acceptance.md)。
- [x] `diff` 按外部规划核对工程和规划哈希、PT 版本、时间、用例、证据及回存关系。删除回显、换工程截图、清空用例、换规划、丢断电轮次和复用时间均阻止交付。见 `out/p5/check-final.log`。
- [x] `package` 按[清单](references/delivery.md)生成包含回存工程、说明、地址表、脱敏配置、报告及截图的 ZIP。新建、返修和访客隔离三包通过解压复核。新建和返修两包另在 Windows 解压并用 PT 打开，均六绿。原始工程与截图仍需人工检查是否含实验凭据。
- [x] `templates`、`batch` 按[批次清单](examples/batch/spec.json)生成两个独立网段、工程目录和待验记录。`SKILL.md` 已接入[新建、返修和独立验收](references/live.md#三条执行路径)，三条路径均经过实机验证。

### 本轮实机检查

- [x] 读取本次 `ipconfig` 和 IOS `show`，核对设备、命令、分页及提示符。终端记录 PC 4/4、0/4 和路由器 4/5、5/5。原生 `PingProcess` 的发送总数有时缺失，此时保留 `UNKNOWN`。
- [x] 各设备和命令串行。快进后仍检查绿灯、租约和 OSPF 邻居。WAN 两轮实测双端 FULL，三项 ICMP 通过。8080 和 8081 的应用层用例未自动采集，`package` 返回 3，未发布交付包。
- [x] 分别采集拓扑和设备窗口，检查遮挡、旧回显和错工程。`basic-lan` 在 Windows 端共用时 87.72 秒，首次、重开、断电轮次分别 16.58、15.93、13.83 秒。三轮均六绿，拿到 `.100/24`，网关和 Peer 各 4/4。复用原生回存件独立复验也通过。

**通过条件**　从题目和已有工程各完成一次交付。解压后的目标工程能直接打开，无需补发配置。删除一项必测证据、换入其他工程截图或清空用例时，报告明确指出缺口并阻止标记交付就绪。

## 最终交付判据

| 需要回答的问题 | 完成依据 |
|---|---|
| 题目要求是否全部覆盖？ | 每条必测需求都能追溯到规划、用例和结果，未覆盖项为零。 |
| 交付文件是否符合规划？ | 目标版本严格检查通过，独立回读无未解释的业务差异，返修原稿保留。 |
| 通信结果是否真实？ | 离线推演和实测分别报告。必测项有目标版本的实机证据，人工项有复核记录。 |
| 保存后是否仍可用？ | 回收的交付副本重开后直接通过关键用例，涉及断电恢复的要求另有复测证据。 |
| 其他人能否复查？ | 交付包能解压复验，工程版本、测试轮次、结果和证据逐项对应。 |

只有以上条件全部满足才标记 `delivery_ready=true`。必测项失败、待验或证据不足时，报告保留已完成的阶段和下一项具体操作。
