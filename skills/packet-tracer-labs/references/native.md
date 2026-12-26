# 导入原稿、比较差异和另存补丁

`pkt-compose import` 导出与原稿绑定的 JSON。改动已有 `.pkt` 时保留原文件和 JSON 里的 `source`。新建工程使用独立规划和 `build`。开发目录可用 `PYTHONPATH=scripts python3 -B -m pkt_compose` 调用相同入口。

## 返修流程

以下命令以本地 8.2.0 串口回存样本为例。`inspect` 将结果放在 `plan` 中，`import -o` 直接写出规划。输出选用新路径。

```bash
pkt-compose inspect out/pt-check/results/example-final.pkt
pkt-compose import out/pt-check/results/example-final.pkt -o out/repair/imported.json
pkt-compose layout out/repair/imported.json --style star -o out/repair/moved.json
pkt-compose patch out/pt-check/results/example-final.pkt out/repair/moved.json --dry-run
pkt-compose patch out/pt-check/results/example-final.pkt out/repair/moved.json -o out/repair/moved.pkt
pkt-compose diff out/repair/moved.json out/repair/moved.pkt
pkt-compose patch out/repair/moved.pkt out/repair/moved.json --dry-run
```

仅重排时，预览的 `changes` 应只涉及设备的 `x`、`y`。`diff` 核对副本时应返回 `identical=true`，最后一条命令应返回 `changed=false`、`changes=[]`。`diff` 成功完成比较即返回 0，是否有内容差异看 `identical`。输入冲突、原稿错配或回读不一致的 CLI 退出码为 2。

`patch` 省略输出路径时也执行预览，`dry_run=true`、`written=false`、`verified=false`。正式另存先在目标目录暂存，沿用原容器和完整 PT 版本，重新解码核对 XML 和业务字段后才发布。`verified=true` 表示通过磁盘回读。无修改时直接复制原始字节。输出与原稿同路径、符号链接或硬链接会被拦截。已有目标内容完全相同时返回 `written=false`，其他已有文件保留原状。

## 读回字段

`native.read_packet(path)` 返回 `schema=1` 的字典。`target` 取原版本的前三段，`source.version` 保存完整版本。旧版本可局部返修，能否从零构建见 `models`。`flows` 初始为空，通信预期由实验要求提供。终端 `ip=dhcp` 表示启用动态取址，磁盘中遗留的网关或 DNS 不证明已经获得租约。

| 字段 | 含义 |
| --- | --- |
| `devices[].id`、`name` | 合法显示名默认用作 ID，其他名称分配避开已有 ID 的 `D1`、`D2` 等。改名只改 `name`，端点继续引用导入时的 ID。 |
| `model`、`kind`、`modules`、`ports` | 硬件型号优先取 `TYPE@model`，保留设备类别、实际装入的扩展卡和绝对槽号，含出厂卡。`ports` 只列硬件可确认的端口，兼容旧版单网卡的 `FastEthernet` 写法。 |
| `source.devices[id].unconfirmed_ports` | 仅见于接线的原始端口名数组，正常设备为 `[]`。例如接线中的 `FastEthernet0/99` 没有对应模块时，保留原链路和警告，供推演器定位故障。 |
| `source.devices[id].vlan_table` | 交换机原生 `VLANS/VLAN` 的编号和名称，键和值均为字符串，包含缺省项。空表为 `{}`，原稿无表时省略字段。 |
| `ios`、`startup` | 按原顺序保存运行和启动配置，包含空行、注释、缩进和未识别命令。`source.devices[id].has_ios`、`has_startup` 区分缺失标签和空块。 |
| `ip`、`gateway`、`dns`、`ipv6`、`gateway6` | 唯一主网卡的地址字段，排除蓝牙辅助口及 DHCP 元数据中的字符串端口。多网卡不猜主口。IPv4 网关和 DNS 优先读设备值，两份非空值冲突时保留警告。 |
| `services`、`wireless` | 由 `services.read(engine)` 提取。旧版 PPPoE、重复 DHCP 绑定、首页副本冲突等会留下 `warnings` 和 `source.devices[id].service_error`，原始块仍可随布局保存。 |
| `links` | `L1` 起按原始链路顺序编号，`a`、`b` 用 `设备ID:完整端口名`。`FUNCTIONAL=false` 对应 `down=true`。串口 `dce` 为设备 ID，`clock` 优先取对应接口运行命令，其次取端口 `CLOCKRATE`。 |
| `notes` | 仅提取 `PHYSICALWORKSPACE/NOTES/NOTE` 的 `x`、`y`、`text`，保留原稿中的 UUID、层次和其他属性。 |

`source.requires_original=true` 表示 JSON 依赖原稿。`source.sha256`、`format`、`version` 记录文件身份，`binding`、`view`、`protected` 用于发现元数据误改、核对原始业务视图和受保护的 XML。`source.devices[id]` 保存原始序号、`save_ref_id`、物理路径、显示型号、已装槽位和 `ports` 原始记录。IOS 设备的 `interfaces` 另列从原运行配置识别的接口 IPv4、时钟和显式 `shutdown` 状态。`source.links[id]` 保存链路序号、两端引用及串口的 `dce_dev`、`dce_port`。旧版导出稿缺少这些证据时，请用原文件重新 `import`。

`source.unknown` 列出未完整映射到规划的 XML 分支路径。`source.unparsed` 按设备、配置类型和从 1 开始的行号列出推演器未解析的命令。导出稿和差异可能含口令、配置原文或网页正文，公开报告需脱敏。

## 补丁约束

- `native.diff(before, after)` 返回由 `path`、`before`、`after` 组成的差异列表。原稿间按物理叶节点 UUID 和原生设备引用对齐改名，两者指向不同设备时停止。新建的展开规划与原稿比较时，使用唯一设备名、已装卡槽和接线端点对应规划 ID。文件名、诊断信息、通信预期与布局偏好不参与原生业务比较。
- `native.patch(src, plan, dst=None)` 接受完整的导入规划。保留设备和链路的 ID、型号、模块和端口表，数组可重排。设备可改名称、逻辑坐标、电源、运行和启动配置。改名同步已有 `SYS_NAME`、物理叶节点和旧版路径。IOS 的 `hostname` 随配置行独立编辑，修改 `ios` 不会自动覆盖 `startup`。
- 修改 `ios` 中可识别的物理接口 IPv4 地址或串口时钟时，补丁同步相应端口的 `IP`、`SUBNET`、`CLOCKRATE` 和已有的 `CLOCKRATEFLAG`。只改 `startup` 时保留当前物理端口状态。
- 物理接口运行配置改为 `shutdown` 或 `no shutdown` 时，同步该口 `POWER`，回读时逐口核对。PT 回存可能省略 `no shutdown`，保留原接口块并移除 `shutdown` 也会启用该口。只改接线、坐标或逻辑子接口时保留物理电源。端口映射不唯一、批量 `interface range` 开关操作、目标口缺失或重复 `POWER` 时停止。
- 原稿之间逐项比较 VLAN 名称和增删，路径如 `devices[SW1].vlan_table[10]`。比较新建设计和回读稿时，原生表由 `verify` 核对。补丁保留原生表及扩展属性。改稿时检查单个 VLAN 的声明、紧随其后的名称及接入口归属，PT 省略运行声明时参考 `startup`。发现名实冲突、缺项或删除声明会遗留表项时停止。需要修改 VLAN 数据库时请在 PT 中处理后重新导入。
- 终端支持 IPv4 静态地址、DHCP、网关、DNS 和单个静态 IPv6 地址及网关。静态 IPv4 切至 DHCP 会清空沿用的静态字段。网关和 DNS 同步设备及主网卡。更换服务、认证、模块或多地址配置需要单独处理。既有注释可按原顺序修改坐标和文字。
- 已有铜缆可更换端点、切换 `straight` 和 `cross`。串口换口时保持指定 `dce`，按新的 DCE 口读取 `clock`。更换 DCE 设备须明确填写其 ID。接口上的地址和时钟命令不会随线迁移，调整时钟需改对应的 `ios`，需要重启生效时同步修改 `startup`。`down` 只编辑原本存在 `FUNCTIONAL` 的链路。
- 仅见于接线的端口允许原样保留和布局另存。修改这条链路时须把未确认的端点换到已确认且介质匹配的空闲端口。更换后的端口证据以重新读取的副本为准。
- 重复设备名、重复引用、悬空端点、端口复用或 DCE 错配会定位冲突并停止。原稿哈希变化后仅允许对受保护结构一致、已完整满足补丁的副本做零差异重放。回读分别核对物理端口及设备和网卡两份网关、DNS，原稿已有冲突可保持原样。PT 另存可能重分配引用，继续编辑前重新导入该回存文件。

定向回归使用 `python3 -B -m pytest -p no:cacheprovider -q scripts/test_native.py`。回读之后仍需按 [验收说明](verification.md) 执行严格检查、目标版本打开、端口三角、通信和保存重开复测。串口红色折线本身没有故障含义。
