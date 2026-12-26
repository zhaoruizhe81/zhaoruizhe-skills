# 验收链：gate → 打开 → 三角 → ping → 交付证据

已有题目规划时优先用 [run、diff、package](live.md) 逐项验收。下列底层命令用于分步排障。`pkt_guard.py evidence` 只检查文件和截图的基本条件，不能替代带外部规划、命令回显及重开记录的实机核对。

`.pkt` 最容易骗人的地方，是「文件层检查全绿、上机却是死线」。真实事故：一份
11 设备的实验稿 `pkt_lint` 报 `PASS 0 errors 0 warnings`，PT 打开正常、配置全在，
但三根线上的口 `state up / line protocol down`，为它耗了一整晚。旧检查只看
「配置行之间是否自洽」，不看「PT 引擎会不会给这根线建链」。

所以文件层检查拆成了两半（配置自洽 + 引擎事实），而且任何文件层检查都替代不了上机。
每一关只回答一个问题，不过就停。

| 关 | 命令 | 回答的问题 | 耗时 | 看不见什么 |
|---|---|---|---|---|
| 文件 gate | `pkt_guard.py gate X.pkt --target 9.0.1` | 文件里有没有已知会让 PT 出错的东西 | 秒级 | 规则之外的引擎行为 |
| L1 打开 | `pt_open.ps1` | PT 肯不肯加载 | 十几秒 | 加载后线亮不亮 |
| L2 三角 | 截图 + `pkt_guard.py lines --require` | 可见端口是否全绿、数量是否达标 | 一分钟 | 端口是否一一对应、三层是否连通 |
| L3 功能 | 设备 CLI / PC 命令行 | ping、DHCP、HTTP、认证 | 分钟级 | 配置有没有进 startup |
| 交付 | `pkt_guard.py evidence DIR` | 东西齐不齐、名字干净不干净 | 秒级 | 截图内容是不是那台设备 |

---

## 一、文件 gate

```bash
python3 scripts/pkt_guard.py gate out/lab.pkt --target 9.0.1
python3 scripts/pkt_guard.py gate out/lab.pkt --target 9.0.1 --json
```

`gate` 使用 `pkt_lint.check(strict=True)`，按目标版本前三段比对，有 E 或 W 都退出 1。`gate`、`ports`、`lines`、`evidence` 支持 `--json`，报告含 `verdict` 和 `exit_code`。单独的 `pkt_lint.py check` 默认容许警告。
检查项按下表归类。

| 族 | 规则 | 级别 | 为什么是这个级别 |
|---|---|---|---|
| 文件结构 | `invalid-xml`、`invalid-structure`、`invalid-port-table`、`no-physical-workspace` | E | XML 解析失败、缺少必需结构或端口表有歧义时停止检查 |
| 设备与链路 | `missing-save-ref-id`、`invalid-save-ref-id`、`duplicate-save-ref-id`、`duplicate-device-name`、`dangling-endpoint`、`duplicate-endpoint` | E | 按文件版本解析设备引用，禁止歧义和端口复用 |
| 线缆与时钟端 | `invalid-cable`、`invalid-dce`、`dce-endpoint-mismatch` | E | 检查介质和铜缆类型是否冲突。串口的时钟端必须同时匹配一端的设备与端口 |
| **引擎事实** | `no-such-port` | E 或 W | 可明确推导端口表的机型报错，复杂布局未匹配时报警告。两者都需核对，错误的端口名可能导致整个工程无法打开 |
| **引擎事实** | `mdix-straight` | E | 10BASE-T 扩展卡口（WIC-1ENET / NM-1E 这类）没有 auto-MDIX，直通线接主机网卡后 `state up` 但 `line protocol` 永远 down；`shutdown/no shutdown`、重新拖线、等再久都没用，唯一的修法是换交叉线 |
| **引擎事实** | `serial-red-line` | I | 串口线在画布上就是红色折线（PT 自带示例同样），颜色不是状态，只提醒你去读两端三角 |
| 配置自洽 | `no-interface-block`、`power-off`、`shutdown`、`speed-duplex-preset`、`routed-and-trunk`、`trunk-facing-access`、`vlan-mismatch` | W | 接了线却起不来，或起来了不转发 |
| 配置自洽 | `duplicate-ip`、`duplicate-mac`、`gateway-mismatch`、`gateway-not-in-subnet` | W | 可能出现 IP 冲突或走错网关。仅在配置中出现网关的 `gateway-only-in-config` 为 I |
| 持久化 | `startup-empty` | W | PT 7 及以上有运行命令却没有有效启动命令。空白、`!` 注释、`exit` 和 `end` 都不算有效命令 |
| 版本 | `version-mismatch` | W | 只在给了 `--target` 时比对。只改版本字段不能证明兼容性，需用对应版本的 PT 实测 |

设计原则不变：**工具独立于生成器**。文件是 `Lab()` 生成的、手改 XML 的、还是客户给的，
都问同一句话。

`pkt_topology.py` 负责解析 XML 与槽位。`pkt_lint.py` 按已接线数据口的最终配置检查 `shutdown`、速率和双工，包括防火墙等设备上能够匹配的接口块。只有路由器、交换机和多层交换机缺少对应接口块时才报 `no-interface-block`。未接线接口的 `speed 100` 不影响其它接口。

先用 `python3 scripts/pkt_surgery.py autofix src.pkt --dry-run` 查看拟修改的对象，再指定独立输出文件。自动修复只改符合 `mdix-straight` 规则的线、路由器端口的 `POWER`/`FULLDUPLEX` 和缺失或为空的启动配置。`power-off` 需人工核实整机电源。`no-such-port` 用 `pkt_guard.py ports X.pkt` 查槽位推导出的名字。已有启动配置仅在 `sync-startup --overwrite` 时主动覆盖。

---

## 二、L1 打开与保存

```powershell
powershell.exe -NoProfile -File C:/Users/Public/ptctl/pt_open.ps1 -Path C:/Users/Public/lab-0123456789ab.pkt
```

| 输出 | 含义 |
|---|---|
| `LOADED title=Cisco Packet Tracer - <路径>` 且退出 0 | 提交过新的文件路径，原主窗口匹配完整路径、可用且没有残留弹框 |
| `ERR=ALREADY-OPEN` | 已经打开同一路径，缺少本次加载证据。使用 `xfer.sh push --versioned` 的新路径，或正常关闭当前测试工程再打开 |
| `ERR=UNSAVED` | 停在保存确认框，先取消并核实当前工程。确定要保存才显式使用 `-SaveCurrent` |
| `ERR=STARTUP-DIALOG` | PT 启动异常，例如 DLL 验证失败。记录原文和版本，保留安装与签名检查设置 |
| `ERR=NOWINDOW Packet Tracer is not running` | 先跑 `pt_launch.ps1` |
| `ERR=DIALOG` / `ERR=TIMEOUT` | 核对窗口列表。发现 `Incompatible File` 时先查目标版本和接口名 |
| `ERR=DIALOG-LAYOUT` | 保存确认框尺寸和已知布局不符，脚本拒绝盲点，截图后人工处理 |

`-Path` 使用 `PUSH-OK` 给出的实际文件名。保存前关闭设备窗口，`pt_save.ps1 -Path` 要求 PID、句柄、完整工程路径与前台焦点匹配。`CHANGED=True` 且退出 0 后再拉回本地，核对 `gate`、启动配置和链路。`ERR=UNCHANGED` 退出 3，缺少写盘证据。保存过程中看到异常也可能已有部分写入，先核对文件，再决定是否重试。

---

## 三、L2 三角：线色不是状态，三角才是

```bash
python3 scripts/pkt_guard.py lines shot.png --require
python3 scripts/pkt_guard.py lines shot.png --min-triangles 6 --debug out/overlay.png --json
```

判定的对象是**设备端口上的状态三角**：绿 = up，红 = down，橙 = STP / 协商中。
线身颜色不参与判定——串口线是红色折线，直通线是黑色实线，交叉线是黑色虚线。
把红线当故障，会让人去修一根好线（事故当晚就是这样误判串口的）。

| 结果 | 含义 | 下一步 |
|---|---|---|
| `PASS` | 有绿三角、无红、无橙 | 进 L3 |
| `FAIL` | 有红三角、数量不足或解码失败 | 按原图坐标检查对应端口，核实截图是否完整 |
| `WAIT` | 有橙点，STP 可能还在收敛 | 过 30–60 秒重拍。刚上电时也可能短暂出现红三角，待启动完成再复核 |
| `NONE` | 裁剪区里一个三角都没有 | 默认仅探测，单图退出 0。`--require` 或 `--min-triangles N` 时退出 1 |

拍摄条件（算法按这些标定）：1920x1080、PT 主窗口最大化、画布 100% 缩放。
默认裁剪框 `(0,160,1895,850)` 取的是标签栏以下、时间栏和设备箱以上的画布区；
原图容不下默认框时检测整图。可用 `--box x0,y0,x1,y1` 指定图内区域。坐标与 `--debug` 标注始终以原图为准，输出路径不得与整批任一输入指向同一文件。

已知三条链路的六个端点都应可见时，用 `--min-triangles 6`。这只是数量下限，须对照拓扑排除遮挡、重叠和同色图标。`pkt_image.py` 通过颜色、腐蚀、连通域大小和形状过滤细线与大色块。缩小画布会让三角小于检测下限。多图结果按失败 1、等待 3、通过 0 的顺序判定，红灯和橙灯同时出现时优先处理红灯。

打开文件后至少等 60 秒再拍：2950 的 STP 收敛约 50 秒，IOS 启动约 1 分钟。

---

## 四、L3 功能：拿命令输出当证据

L2 只说明口是 up 的，下面每条都要有输出或截图。

| 验证项 | 在哪做 | 通过标准 |
|---|---|---|
| 端口状态 | 路由器/交换机 CLI：`show ip interface brief` | 所有接线口 `up / up` |
| 串口认证 | 路由器 CLI：`show interfaces serial 0/0/0` | `up / line protocol is up (connected)`、`Encapsulation PPP`、`LCP open` |
| 认证配置 | 路由器 CLI：`show run` | `username <对端> password …`、`ppp authentication pap`、`ppp pap sent-username …` |
| 端到端 | PC 命令行：`ping <服务器>` | 4/4。第一次丢 1–2 个是 ARP，重跑一轮 |
| DHCP | PC → Desktop → IP Configuration | 先观察是否已自动勾选 DHCP，再核对池内地址与网关。验收预配置时不要手动切换 |
| HTTP / NAT | PC → Web Browser → `http://<服务器>` | 页面出来；跨 NAT 时 TTL 比直连小 |
| 启动配置 | 路由器 CLI：`show startup-config` | 有内容（`Using N bytes`） |
| 重启不丢配置 | 路由器 CLI：`reload`，重启后 `show run` | 配置原样回来。会在设备上真重启，交付前做，之后不要误存 |

操作手法（开设备窗口、输入命令、重启后先回车、DNS 卡住用 Ctrl+Shift+6）
见 `references/pt-gui-automation.md`。

---

## 五、语义读回：写进去的到底是不是那些行

```bash
python3 scripts/pkt_lint.py configs out/lab.pkt -o out/cfgs
diff -u expected/SW1.cfg out/cfgs/SW1.cfg
python3 scripts/pkt_lint.py dump old.pkt -o /tmp/before.json
python3 scripts/pkt_lint.py dump new.pkt -o /tmp/after.json
```

`configs` 导出运行配置，写入前会校验清洗后的设备文件名、Unicode 规范化、大小写以及已存在的文件。撞名时改用干净目录或先解决重名。另查 `STARTUPCONFIG`、`PORT_GATEWAY` 和物理节点。PT 回存时会补默认配置和配电设备，对比主机名、业务接口、DHCP 池、启动配置内容与真实链路端点。

---

## 六、交付证据门

```bash
python3 scripts/pkt_guard.py evidence deliver --min-shots 4 --target 9.0.1 --topology shots/topology.png --min-triangles 6 --forbid 张三 李四 --json
```

顶层至少一份 `.pkt`，默认每份都过 `gate`。顶层 `.md`、`.txt`、`.docx` 中合计至少有 3 个不同的合法 IPv4，`--forbid` 按文件名和文档文字核查。所有候选截图均需完整解码，PNG 还需通过分块校验并带有完整的 `IEND`。空文件、坏图和没有状态三角的整包都失败。

默认自动识别含状态三角的截图，纯红或纯橙也参与判定。遇到 CLI 同色字符或图标干扰，重复 `--topology FILE` 逐一列出所有拓扑截图，其余图片只做解码。每张指定的拓扑都要检出三角，数量达到各图共用的 `--min-triangles` 下限。退出 1 优先于 WAIT 3。另读图确认设备身份、ping 收发计数和 DHCP 地址。

---

## 七、加一条规则的标准动作

一条教训只有变成可执行的 gate 才算沉淀下来，顺序是：

1. 留一份「必挂」样本。能用 `pkt_core` 现场生成的就不存二进制夹具
   （`scripts/test_guard.py` 就是这么做的）。
2. 规则写在 `pkt_lint.py`，能修的再抽一个 `find_x()` 供 `pkt_surgery.py` 复用，
   判定和修复才不会漂移（`find_mdix_straight` 是范例）。
3. 修法要么进 `autofix`（机械可修的），要么写进 FIX 提示（需要人判断的）。
4. 在 `scripts/test_*.py` 加 `test_*(tmp)` 用例，覆盖命中、修复和正常接法。脚本与 pytest 都能发现。
5. `python3 scripts/test_guard.py --samples pt9samples/` 追加检查目录顶层的官方 `.pkt`。缺目录或空样本退出 2，错误退出 1，样本警告只报告。
6. 在 `SKILL.md` 的事实节补一句「为什么」，让下次的人知道这条规则从哪来。

PC、服务器、WRT300N 和无线 AP 不按槽位推导端口名，`no-such-port` 对这些设备的覆盖有限。`mdix-straight` 能识别已知主机铜缆网卡与路由器 10BASE-T 扩展卡的连接。遇到未知端口或无线网卡时，工具保留原线型。`large_campus.pkt` 中 AP 的红三角仍需上机排查。

---

## 八、库里的验收工具（设计参考）

`aacanadaa/packet-tracer-pkt-format` 的 `tools/` 不在 pip 包里，要用得先 clone：

```bash
git clone --depth 1 https://github.com/aacanadaa/packet-tracer-pkt-format /tmp/pktlib
```

| 工具 | 判据 | 对我们的价值 |
|---|---|---|
| `audit_links.py` | 线缆 ≠ 接口状态：`no-interface-block` / `shutdown` / `routed-and-trunk` / `trunk-facing-access` | `pkt_lint.py` 的同类项按它的语义做，可直接对拍 |
| `audit_ios_commands.py` | 配置行「语料库证明」：PT 的 IOS 是真实 IOS 的子集，一行命令可以字节正确、加载不报错，却被 CLI 静默丢弃 | 要查「这行 PT 到底认不认」得上它 |
| `pt_accept.py` | 只看窗口标题 `Incompatible File` | L1 的标准实现，含「不要 OCR」的教训 |
| `pt_runtime_verify.py` | Linux + Xvfb 下真机：STP 收敛、端到端 ping、逐层截图；每个 stage 先写证据再允许失败 | L3 的工业级版本，Windows 上用本技能的 `pt_*.ps1` |

`audit_links.py` 的三条实测结论：`link()` 只画线不配接口会造出「87 个端口没一个能 up」；
防火墙配置末尾一条 `shutdown` 会把 outside 口一起关掉；同端口既 routed 又 trunk，
后应用的块生效。

注意作者文档对线色的验证只到「打开无错」这一层，它写的
"renders red until the simulated interfaces finish coming up" 不成立：
`mdix-straight` 的线等多久都不会绿。

---

## 九、版本兼容性

- 数据模型能读 4.1–9.0.1 两个容器家族；PT 9.0.1 能直接打开官方 5.2 / 6.0 的示例文件。
- 作者文档：用 9.0.1 模板**生成**的文件在 6.2 打不开（缺 `UUID_STR` 等），未复测。
- 本次仅对两个 9.0.1 模板生成的测试副本调整了版本字段。两份在 8.2.0 上都通过打开、保存和连通验证。具体设备与接口见 `SKILL.md` 第 5 节。

目标版本与模板不同时，优先选用同版本的原生底稿。改版本串无法保证其他工程或设备兼容。
版本不是线起不来的原因——当晚在 8.2 和 9.0.1 上看到的是同一组现象
（串口红折线 + 10BASE-T 直通线红三角），换版本没有也不会改变它们。
