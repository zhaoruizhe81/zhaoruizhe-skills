# 验收链：从「代码跑通」到「真机能用」

`.pkt` 最容易骗人的地方是：文件生成没报错、XML 能解析、甚至 `pkt export` 也能出图，
但 PT 打开是空白、端口全红、或者干脆拒绝加载。

本文给出四层验收，越往下越贵，能过就别往下加码。

```
L0 结构自检   pkt_lint.py check          ← 每次 save 后必跑，秒级
L1 加载准入   窗口标题 / headless 探测    ← 每次交付前必跑，分钟级
L2 语义读回   pkt_lint.py configs + diff  ← 改配置后必跑，秒级
L3 运行时     ping / 灯 / 截图            ← 交付验收，十分钟级
```

---

## L0 结构自检（本技能自带）

```bash
python3 scripts/pkt_lint.py check out/lab.pkt          # 人读报告
python3 scripts/pkt_lint.py check out/lab.pkt --json    # 机器读
python3 scripts/pkt_lint.py check out/lab.pkt --strict  # 警告也算失败
```

它检查的是「这根线到底能不能 up」，而不是「文件格式对不对」：

| 级别 | 项目 | 后果 |
|---|---|---|
| E | `no-physical-workspace` | PT 报 corrupted Physical Workspace data，打不开 |
| E | `missing-save-ref-id` / `duplicate-save-ref-id` | 链路解析错设备，或整份文件被判损坏 |
| E | `dangling-endpoint` | 线连到不存在的设备 / 端口，PT 可能整份拒绝 |
| W | `no-interface-block` | 接了线但 running-config 没有对应 `interface` 块 → 链路必死 |
| W | `shutdown` | 端口管理性 down（常见于防火墙配置末尾一条 blanket `shutdown`） |
| W | `routed-and-trunk` | 同端口既 `no switchport`+`ip address` 又 trunk，后者生效，退回二层 |
| W | `trunk-facing-access` / `vlan-mismatch` | 链路物理 up 但不转发 |
| W | `speed-duplex-preset` | 预置 `speed 100` / `duplex full` 会让端口 down/down |
| W | `duplicate-ip` / `gateway-not-in-subnet` / `gateway-mismatch` | IP 层不通或走错网关 |
| W | `duplicate-mac` / `power-off` | 设备判重 / 设备开机是关的 |

设计原则：**工具独立于生成器**。不管文件是 `Lab()` 生成的、手改 XML 的、还是别人给的，
都问同一句话——这些线的两端能 up 吗。

---

## L1 加载准入：只认窗口标题

PT 对「无法解析的文件」只有一种提示：标题栏变成

```
Incompatible File -- Cisco Packet Tracer
```

实测已确认的触发原因包括：**单个端口名匹配不上该设备任何端口**。一条坏名字不是废一根线，是整份文件打不开。

硬规矩：

- **不要用截图 + OCR 判断**。弹框可能在截图之后才出现，OCR 又常漏灰底灰字——
  历史上有两次因此把被拒文件报成通过。
- 判定只看标题字符串，或 headless 启动后进程返回值 + 窗口标题。
- 打不开时**不要猜**：用二分法删一半 `LINK` 再试，两次就能定位到具体那条线。
  库里的 `tools/pt_bisect.py` 就是干这个的（需要 clone 仓库，见下）。

---

## L2 语义读回：写进去的到底是不是那些行

`set_running_config()` 的入参是纯命令行列表，最容易出的是「以为写进去了」：

```bash
python3 scripts/pkt_lint.py configs out/lab.pkt -o out/cfgs
diff -u expected/SW1.cfg out/cfgs/SW1.cfg
```

同时用 `dump` 拿结构化 IR 做前后对比：

```bash
python3 scripts/pkt_lint.py dump old.pkt -o /tmp/before.json
python3 scripts/pkt_lint.py dump new.pkt -o /tmp/after.json
python3 -c "import json;a=json.load(open('/tmp/before.json'));b=json.load(open('/tmp/after.json'));print([d['name'] for d in b['devices']])"
```

这一步能抓住三类静默失败：

1. `set_running_config` 写进去了，但 `<STARTUPCONFIG>` 没同步 → 打开是空配置；
2. 端口 IP 写了 `<IP>` 却漏了 `<PORT_GATEWAY>` → 终端能通直连、不能出网；
3. 设备改了名，但 `interface` 块里的 hostname / 物理 NODE 名没跟上。

---

## L3 运行时验收（真 PT）

判据三条，缺一不算过：

1. `show ip interface brief` 里**所有接线的口** `up / up`（不是只有你关注的那两个）；
2. 交换机 ping 对端 4/5 以上；
3. 终端 ping 服务器 4/4。

GUI 自动化的坐标、粘贴方式、密码输入、截图要求见 `references/pt-gui-automation.md`。
有 Linux CI 时可走 PT 的 headless 模式（库已验证 9.0.1）：

```bash
xvfb-run -a /usr/local/bin/packettracer /tmp/verify/lab.pkt
```

---

## 库里的四个验收工具（设计参考）

`aacanadaa/packet-tracer-pkt-format` 的 `tools/` 里已有成熟实现。**它们不在 pip 包里**
（`pip install packet-tracer-pkt-format` 只装 `src/pkt_core`），要用得先 clone 仓库：

```bash
git clone --depth 1 https://github.com/aacanadaa/packet-tracer-pkt-format /tmp/pktlib
ls /tmp/pktlib/tools
```

| 工具 | 判据 | 对我们的价值 |
|---|---|---|
| `audit_links.py` | 线缆 ≠ 接口状态：`no-interface-block` / `shutdown` / `routed-and-trunk` / `trunk-facing-access` | 我们 `pkt_lint.py` 的同类项就是按它的语义做的，可直接对拍 |
| `audit_ios_commands.py` | 配置行「语料库证明」：PT 的 IOS 是真实 IOS 的**子集**，一行命令可以字节正确、加载不报错，却被 CLI 解析器**静默丢弃** | 我们目前只查语法常识（speed/duplex），要做「这行 PT 到底认不认」得上它 |
| `pt_accept.py` | 只看窗口标题 `Incompatible File -- Cisco Packet Tracer` | L1 的标准实现，含「不要 OCR」的教训 |
| `pt_runtime_verify.py` | Xvfb 下真机：STP 收敛、端到端 ping、逐层截图、跨版本准入；每个 stage **先写 evidence 再允许失败** | L3 的工业级版本，做不到就抛 `StageFailure`，绝不报未看到的成功 |

`audit_links.py` 的三条实测结论值得直接记住：

- 用 `link()` 只画线不配接口，会造出「87 个端口没一个能 up」的实验——线通往处不是配置；
- 防火墙配置末尾一条 `shutdown` 会把 outside 口一起关掉（5 台设备同时中招）；
- 同一端口既 routed 又 trunk，后应用的块生效，端口静默退回二层。

`audit_ios_commands.py` 的方法论更狠：把真实 `.pkt` 语料里出现过的每条命令归一化成签名，
建一张「PT 实际存过这些行」的白名单，然后逐行判定 `ATTESTED` / `UNATTESTED`。
这解决的是「语法对但 PT 不认」这一类最难查的坑。

---

## 门禁链（gate chain）

库用「gate 0 → gate 6」的链式门禁组织验收：每一关只回答一个问题，不过就停，不往下走。
移植到本技能就是：

```
gate 0  文件能 decode / encode 往返           pkt info
gate 1  结构自检无 E                          pkt_lint check
gate 2  PT 能加载（标题不出现 Incompatible）   人工或 pt_accept
gate 3  所有接线端口 up/up                     show ip interface brief
gate 4  端到端 ping 通                        人工或 pt_runtime_verify
gate 5  配置读回 == 预期                       pkt_lint configs + diff
gate 6  版式/可读性（对齐、不压字、不重叠）     人工
```

好处是失败时你知道停在哪一关，而不是「反正打不开」。

---

## 版本兼容性（决定能不能直接用库）

库围绕 9.0.1 构建，向下兼容的边界写在 `docs/PT901_COMPATIBILITY.md` 与 `docs/LEGACY_FORMAT.md`。
已确认的硬事实：

- 数据模型能读 4.1–9.0.1 两个容器家族（byte-exact codec 在 1058 个真实容器上往返一致）；
- 用 9.0.1 模板**生成**的文件在 6.2 打不开（缺 `UUID_STR` 等）；
- 重打包的 7.3.1 / 9.0.1 文件都能正常打开，渲染差异仅 92 / 1,600,000 像素（运行计时器）。

所以：**读取可以跨版本，生成必须同版本。**
教学场景大量是 6.2 / 7.x，主路线永远是「拿同版本原生文件当底稿做手术」。
