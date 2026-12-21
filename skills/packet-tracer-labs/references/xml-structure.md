# .pkt 容器与 XML 结构

> 本文以 **PT 9.0.1.0858 真实文件** 为准校对过。6.x/7.x 的差异集中在第 7 节，
> 凡标「9.x」的字段在旧版本里可能整体不存在。

## 1. 容器层

```
.pkt  --[字节反转 + XOR]-->  Twofish-EAX --[XOR(len-i)]--> qCompress --> UTF-8 XML
      key = 0x89 ×16, iv = 0x10 ×16（PT 4.1–9.x 通用）
```

`pkt_core.codec.container.decode(path)` 一步解到底，返回对象带 `.xml`（**bytes**）、`.format_name`、版本信息。
回写用 `encode_bytes(xml, cont.format_name)`——本机安装版没有 `original=` 参数，直接写 `encode_bytes(xml, fmt)`。

`.xml` 是 bytes，不是 str。所有正则都要 `rb"..."`。

## 2. 根结构

```xml
<PACKETTRACER5>
  <VERSION>9.0.1.0858</VERSION>
  <NETWORK>
    <DEVICES><DEVICE>…</DEVICE>…</DEVICES>
    <LINKS><LINK>…</LINK>…</LINKS>
  </NETWORK>
  <PHYSICALWORKSPACE>…</PHYSICALWORKSPACE>
  <SHAPETESTS/>
  …
</PACKETTRACER5>
```

`<DEVICE>` 块之间**不嵌套**，可以安全用 `<DEVICE>.*?</DEVICE>` 非贪婪切分。

## 3. DEVICE 块

```xml
<DEVICE>
  <ENGINE>
    <TYPE customModel="" model="2911">Router</TYPE>
    <NAME translate="true">R1</NAME>
    <POWER>true</POWER>
    <SYS_NAME>R1</SYS_NAME>
    <SAVE_REF_ID>save-ref-id:9079259186612554878</SAVE_REF_ID>
    <GATEWAY>…</GATEWAY>              <!-- 终端有，交换机/路由器常无 -->
    <RUNNINGCONFIG><LINE>!</LINE><LINE>hostname R1</LINE>…</RUNNINGCONFIG>
    <STARTUPCONFIG/>
    <MODULE>…<SLOT><MODEL>…</MODEL>…<PORT>…</PORT>…</SLOT></MODULE>
  </ENGINE>
  <WORKSPACE>
    <LOGICAL>
      <X>960.0</X><Y>412.0</Y><DEV_ADDR>201996400</DEV_ADDR>
    </LOGICAL>
  </WORKSPACE>
</DEVICE>
```

要点：

- `<TYPE customModel="2950-24" model="">Switch</TYPE>` 的文本是设备类别。显示型号优先取非空 `customModel`，再取 `model`。推导硬件槽位时优先看实际 `model`，避免让自定义显示名改变接口表。
- `<SAVE_REF_ID>` 是设备的稳定标识（形如 `save-ref-id:9079259186612554878`），**9.x 的链路用它引用设备**。
  它必须全局唯一；重复会让 PT 把线连错设备或直接判定文件损坏。
- `RUNNINGCONFIG` 是 `<LINE>` 数组，**每行一条、不带提示符**，`!` 也要自己写。PT 加载时直接当作
  `show running-config` 应用，622 行已验证可加载，没有单命令上限。
- `set_running_config()` 接受原始配置行，按 XML 文本转义 `&`、`<`、`>`，中文和反斜线原样读回。不要预先转义。`pkt_edit.py` 只替换目标片段，`save()` 校验后按原容器编码并原子替换目标文件。
- `set_running_config()` 默认同步已有的 `STARTUPCONFIG`。有意保留差异时传 `sync_startup=False`。缺失或空的启动配置用 `sync_startup()` 补，覆盖已有有效命令须显式使用 `overwrite=True`。
- 检查和同步共用 `has_ios_commands()`。空白、`!` 注释、`exit`、`end` 都不算有效命令。补齐启动配置时保留有内容的注释。运行配置没有有效命令时，即使传 `overwrite=True` 也跳过同步。启动配置含未知元素或混合文本时先人工核对。
- `<LOGICAL>` 里的 `<X>/<Y>` 是逻辑视图坐标；只在 `<LOGICAL>` 之后替换第一次出现，否则会误伤别处的 X/Y。
- `ENGINE/POWER` 控制整机，`PORT/POWER` 控制端口。`normalize-ports` 只动实际端口的 `POWER` 和 `FULLDUPLEX`，保留整机及其它区域的同名字段。

## 4. 端口与 IP

`<PORT>` 块包含电气、介质和地址字段，**没有逻辑端口名**（没有 `GigabitEthernet0/1` 这种字符串，也没有 `<NAME>`）：

```xml
<PORT>
  <ACL_IN_ID/>
  <TYPE>eCopperGigabitEthernet</TYPE>
  <POWER>true</POWER>
  <MEDIATYPE>…</MEDIATYPE>
  <BANDWIDTH>…</BANDWIDTH>
  <SPEED>…</SPEED>
  <MACADDRESS>…</MACADDRESS>
  <BIA>…</BIA>
</PORT>
```

终端（PC / Server）的 IP 也在这里：

```xml
<PORT>
  <IP>172.16.0.2</IP>
  <SUBNET>255.255.0.0</SUBNET>
  <PORT_GATEWAY>172.16.0.254</PORT_GATEWAY>
  <PORT_DNS>0.0.0.0</PORT_DNS>
  <PORT_DHCP_ENABLE>false</PORT_DHCP_ENABLE>
</PORT>
```

- 未配置时是自闭合形式 `<IP/>`、`<SUBNET/>`，替换时必须同时兼容 `<TAG/>` 与 `<TAG>值</TAG>`。
- `<PORT_GATEWAY>` **只存在于终端**；路由器端口只有 `<IP>/<SUBNET>`，没有网关字段。
- 同一设备块里还有一份 `<GATEWAY>`（多在 `</SYS_NAME>` 前后）。它和 `<PORT_GATEWAY>` 必须一致，
  两处不一致的典型症状是「终端有 IP 但 ping 不通任何东西」。
- 每个端口的 `MACADDRESS` / `BIA` 必须唯一（克隆模板会重复），这是 PT 判定文件可加载的四条硬要求之一。

2811 模板的板载口可能带有 `5.1.1.1`、`6.1.1.1`。PT 8.2.0 首次加载时，写了 `ip address` 的接口采用新地址，只写 `shutdown` 的接口仍保留旧地址。从启动配置模拟断电重启后，后者才清空。闲置接口建议显式配置 `no ip address` 和 `shutdown`，让两次加载的行为一致。

`duplicate-ip` 按槽位定位到实际端口，使用 IOS 明确指定的主 IPv4 地址，对未指定或无法映射的接口继续检查物理记录。二级地址、逻辑接口和动态分配结果仍需在 PT 核实。

**端口名不出现在设备块里，但可以按槽位结构推导出来。** 路由器/交换机的口名由
「模块嵌套 + 槽位类型 + 计数」决定：`pkt_guard.py ports X.pkt` 和 `pkt_lint.py` 的
`parse_port_table()` 就是这么推导的（规则表见 SKILL.md §4）。PC、Server、WRT300N、AP
这类设备推导不了，它们的口名只能在设备窗口里看，或从一份能用的文件里抄。

## 5. LINKS

```xml
<LINK>
  <TYPE>eCopper</TYPE>
  <CABLE>
    <LENGTH>1.95782</LENGTH>
    <FUNCTIONAL>true</FUNCTIONAL>                     <!-- 9.x 有 -->
    <FROM>save-ref-id:9079259186612554878</FROM>       <!-- 9.x：save-ref-id；6.x：纯数字序号 -->
    <PORT>GigabitEthernet0/2</PORT>
    <TO>save-ref-id:9024829272346113620</TO>
    <PORT>FastEthernet0</PORT>
    <FROM_DEVICE_MEM_ADDR>191596912</FROM_DEVICE_MEM_ADDR>
    <TO_DEVICE_MEM_ADDR>201996400</TO_DEVICE_MEM_ADDR>
    <FROM_PORT_MEM_ADDR>198098936</FROM_PORT_MEM_ADDR>
    <TO_PORT_MEM_ADDR>199529404</TO_PORT_MEM_ADDR>
    <GEO_VIEW_COLOR>#000000</GEO_VIEW_COLOR>
    <IS_MANAGED_IN_RACK_VIEW>false</IS_MANAGED_IN_RACK_VIEW>   <!-- 9.x 有 -->
    <TYPE>eStraightThrough</TYPE>                     <!-- 内层才是电缆类型 -->
  </CABLE>
</LINK>
```

关键事实（过去文档写错、实测已推翻）：

- `FROM`、`TO` 和 `DCEDEV` 按文件 `VERSION` 解释。7.1 之前使用从 0 开始的设备索引。7.1 到 8.2 之前兼容索引和 `save-ref-id:<数字>`，同一条线也可能混用。8.2 及以后严格使用唯一 `SAVE_REF_ID`。各版本都不按设备显示名猜端点。完整工程的校验、MDIX 修复和串口编辑共用 `pkt_topology.device_references()`。
- `<PORT>` 是**逻辑端口名**（`GigabitEthernet0/2`、`FastEthernet0`），不是编号。
- 一条坏端口名不是废一根线，而是**整个文件打不开**（PT 报 `Incompatible File`，
  不报设备、不报原因）。`pkt_guard.py gate` 的 `no-such-port` 会直接指出哪台设备的哪个名字，
  并列出该设备真实存在的端口名；gate 过了还报 Incompatible，才用二分法删线。
- 删除设备后 6.x 的整数序号会顺移、9.x 的 save-ref-id 不变；两种都要重排链路。
- 交换机 2950-24 的 Console 端口不在 PORT 列表里，直接写字符串 `Console`。
- 电缆类型写在 CABLE 内层 `<TYPE>`：`eStraightThrough` 直通、`eCrossOver` 交叉、
  `eRollOver` 配置线（PC `RS 232` ↔ 交换机 `Console`）。串口线是 LINK 级 `<TYPE>eSerial</TYPE>`。
- 画布上的样子：直通线黑色实线、交叉线黑色虚线、串口线红色折线。线的颜色不是链路状态，
  状态只看设备端口上的三角（见 verification.md §三）。
- 交叉线的写法（照抄 PT 9.0.1 自己保存的文件）：CABLE `<TYPE>eCrossOver</TYPE>` +
  `<GEO_VIEW_COLOR>#f7990d</GEO_VIEW_COLOR>`。`pkt_core` 的 `lab.link(..., kind="copper")`
  只会写直通线，而 10BASE-T 扩展卡口（`eCopperEthernet`，如 WIC-1ENET）没有 auto-MDIX，
  接 PC/Server 必须用交叉线，否则该口 `line protocol` 永远 down。
  `pkt_surgery.py autofix` 会按 `mdix-straight` 的判定结果把该改的线改成这样。
- `dump_links()` 在每条记录中附带 `_index`，重排时与记录一起移动。`set_links()` 用它定位原始模板，保留未改动的内部地址、线缆类型、介质和扩展字段。禁止重复使用同一 `_index`，也不要用铜缆模板改写串口链路。
- 串口的 `DCEDEV` 和 `DCEPORT` 必须共同指向同一端的设备与接口。`set_links()` 按原设备和接口识别时钟端。仅改端口时保留原设备引用写法，若改动的是时钟端则同步 `DCEPORT`。单独的 `<LINKS>` 片段没有设备表，只能按引用文本匹配。原记录缺失或有歧义时停止写入。还需核对新接口的 `clock rate`，编辑链路不会迁移 IOS 配置。
- 组装工程时允许在 `set_links()` 中引入新设备引用。完整工程写完后运行 `gate`，检查新增引用是否能解析到唯一设备和实际端口。

## 6. 物理工作区（最容易漏的一处）

```xml
<PHYSICALWORKSPACE><HOMERACK><CHILDREN><NODE>…<NAME translate="true">SW1</NAME>…</NODE>
```

删设备只删 `<DEVICE>` 块会留下孤儿 NODE，文件结构被破坏。正确做法：删 DEVICE 块后，
按设备名定位 `<NAME translate="true">设备名</NAME>`，向上找最近的 `<NODE>`、向下找 `</NODE>`，整块删掉。
改名同理——`<PHYSICAL>Rack,Main Wiring Closet,旧名</PHYSICAL>` 末段与物理 NODE 的 NAME 都要同步。

没有合法 `<PHYSICALWORKSPACE>` 场景，PT 报 `corrupted Physical Workspace data`。

## 7. 版本差异

| 项 | PT 6.2 | PT 7.3 | PT 8.2 / 9.x |
|---|---|---|---|
| `UUID_STR` | 无 | 部分 | 有 |
| `PHYSICAL_CPUR` | 无 | 部分 | 有 |
| `SAVE_REF_ID` | 无 | 有 | 有 |
| LINKS 的 FROM/TO | 纯数字序号 | 纯数字 / save-ref-id | **save-ref-id** |
| CABLE 的 FUNCTIONAL / IS_MANAGED_IN_RACK_VIEW | 无 | 部分 | 有 |
| `<TYPE>` 的 model 属性 | 常用 customModel | 两者混用 | `model=` 为主 |

结论：**库的 `Lab()` 直接生成的是 9.0.1 文件，交给 6.2 打不开的风险真实存在。**
要 6.2 就用 6.2 原生文件当底稿做手术；要 9.x 才用 `Lab()` 从零建。

## 8. 闭环校验

改完必须验，别只看代码跑通：

```bash
# 1) 结构自检：悬空引用、端口无配置、shutdown、routed+trunk、VLAN 不匹配、重复 IP、网关不一致…
python3 scripts/pkt_lint.py check out/new.pkt

# 2) 读回：每台设备的 running-config 文本（写进去的到底是不是那些行）
python3 scripts/pkt_lint.py configs out/new.pkt -o out/cfgs

# 3) 结构化 IR：设备/端口/配置/链路一次导出，便于 diff 与二次生成
python3 scripts/pkt_lint.py dump out/new.pkt -o out/lab.json

# 4) 库自带视图
pkt info out/new.pkt
pkt export out/new.pkt --format graphviz -o out/new.dot
pkt unpack out/new.pkt -o out/new
```

`export` 出图没有 edge，通常是 LINK 的 `FROM`/`TO` 与设备 `SAVE_REF_ID` 对不上，或 mem 地址是编的。

最终验收只有一个标准：**在目标版本的 PT 里打开，端口指示灯变绿，ping 通。**
自动化的三条判据（窗口标题 / 运行时 ping / 截图）见 `references/verification.md`。
