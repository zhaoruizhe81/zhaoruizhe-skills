# eNSP 离线预置与 EFZ 提取

## 从规划直接生成启动文件

在 `scripts/ensp-forge` 下执行以下命令。输出目录须为空或尚不存在，保持默认 `bootmode=0`。

```bash
forge validate examples/offline_smoke.json
forge build examples/offline_smoke.json --offline -o out/qa
forge verify examples/offline_smoke.json --topo out/qa/OfflineQA.topo
```

将 `out/qa` 整目录复制到 Windows 英文路径，打开 `OfflineQA.topo` 并全选启动。无需 Import Config、`provision` 或首次保存。设备就绪后，将 `WIN_HOST` 设为 Windows 的局域网 IP，再运行 `forge accept examples/offline_smoke.json --topo out/qa/OfflineQA.topo --host "$WIN_HOST" --json out/result.json`。同机省略 `--host` 和参数。路由器和交换机各自组成独立实验。LabA 应能 ping 通 `10.77.20.254` 和 `2001:db8:77:14::10`，到 `10.77.20.10` 的 IPv4 流量应被拦截。

`compiler/config.py` 的 `compile_sections` 统一生成有序配置段。在线脚本追加视图切换命令，离线存档使用 UTF-8、CRLF、`#` 和末尾 `return`。启动文件可能含登录口令，按敏感配置保管。

| 机型 | 离线文件与限制 |
|---|---|
| AR201、AR1220、AR2220、AR2240、AR3260 | UUID 目录中的 `vrpcfg.zip` |
| 通用 Router | UUID 目录中的 `flash.efz`，1 KiB 数据块。离线构建和读盘支持此格式，不用 `efz --base` 修改 |
| AC6005 | `vrpcfg.zip`。WLAN 仅支持 `no-auth`，不使用标准 Telnet 密码命令。AP 由 AC 管理 |
| S3700、S5700 | UUID 目录中的 `flash.efz`，包含压缩的 `vrpcfg.cfg` |
| PC、Server | 拓扑参数。Server 另写 UTF-16LE 的 `PC.xml`，使用静态 IPv4 |

## 生成与返修 EFZ

```bash
forge efz boot.cfg -o out/new/flash.efz
forge efz boot.cfg --base original/flash.efz -o out/revised/flash.efz
python3 tools/extract_efz.py out/revised/flash.efz --json
```

输入须为完整 VRP 保存配置，勿传入 `configs/` 的下发脚本。命令检查基本结构，不逐条校验 VRP 语法。输出必须是新文件。返修时关闭工程，在工程副本中替换对应 UUID 下的镜像，重开后检查 `display current-configuration` 和业务连通性。

`forge efz` 针对 4 KiB 交换机镜像，支持单页分配表和连续多块链，新建 ZIP 最多 504 × 4096 字节。已有镜像按剩余空间分配。`--base` 保留无关记录，要求两条启动路径均指向 `vrpcfg.zip`，目录项与块链唯一可辨。未知布局、路径冲突或空间不足会停止。提取结果的 `startup` 表示磁盘启动候选，`spans` 给出物理区间。运行态 `active` 仍需设备回显确认。

ComposeQA 在下述同版本客户端实测通用 Router 直接放 ZIP 未加载。换为 `build --offline` 生成的 1 KiB EFZ 后首次启动及 Ctrl+S 保存重开均读到 `Generic` 和 `LoopBack0 10.81.20.5/32`，VRP 5.110。S3700、S5700 使用 4 KiB EFZ，在同一轮重开后也通过验收。其他布局和客户端版本需单独验证。

## GUI 对照实验

Windows 客户端文件版本 `1.2.00.510`，VirtualBox `7.2.8`。实验使用全新工程、`bootmode=0`，没有运行 `provision` 或设备内 `save`。拓扑标签和配置名刻意不同，便于区分默认名称和导入结果。

| 设备与操作 | 首次启动 | 工程 Ctrl+S 后 |
|---|---|---|
| Router，AR2220，UUID 目录直接放 ZIP | ZipAR，LoopBack7 为 10.87.0.1/32 | ZIP 的 SHA-256 未变 |
| Switch，S5700，UUID 目录直接放 ZIP | Huawei，启动配置为 NULL，未加载 ZipSW | 原 ZIP 消失，4676 字节 EFZ 无配置候选 |
| Control，S5700，右键 Import Config 导入 ZIP | GuiSW，LoopBack7 为 10.87.0.3/32 | 4964 字节 EFZ，含完整输入 ZIP |

另一次从全新目录打开，**只导入 Control，设备全关机时直接 Ctrl+S**。生成 4164 字节 EFZ。关工程后重开，仅启动 Control，运行与保存配置都恢复了 GuiSW 和环回地址。两份 EFZ 的 `[3948,4147)` 均与输入 ZIP 逐字节相同。偏移只适用于这两份样本。

## 复测

在 `scripts/ensp-forge` 执行 `python3 -m tools.zip_probe --build out/probe`，目标目录必须尚不存在。将整个目录移至 Windows 英文路径，打开 `ZipProbe.topo`。右键最右侧 Control → Import Config，选 `import/vrpcfg.zip`。左侧两台保留原样。

- 首轮启动全部设备，就绪后执行 `python3 -m tools.zip_probe --observe 127.0.0.1`，再按 Ctrl+S。另机执行时换成 Windows 地址。输出为只读回显，需对照上表判断。
- 第二轮从新生成的目录重复导入，直接 Ctrl+S，关闭并重开。只启动 Control，用 `python3 -m tools.zip_probe --control 127.0.0.1` 查看。确认控制台 2000–2002 属于该实验，命令只查询固定端口。

两次实验使用标准 DEFLATE ZIP，根目录仅有 `vrpcfg.cfg`，UTF-8、CRLF、`#` 分段、`return` 结尾。实验验证了设备名和环回地址。`configs/` 中供逐行下发的命令脚本包含视图切换等指令，不宜原样压成启动配置。其他机型、版本和复杂业务需单独验证。

## 只读提取

```bash
python3 tools/extract_efz.py /path/to/flash.efz --json -o out/cold-check
```

省略 `-o` 只列结果。指定新目录会导出 `candidate-001.cfg` 等原始配置和 `manifest.json`。已有目录受保护。退出码 0 表示找到候选，1 表示未找到，2 表示参数或文件错误。仅扫描普通单卷 ZIP 的存储或 DEFLATE 条目，每份配置上限 8 MiB。检查 `warnings`，导出的配置可能含凭据。

旧工程的 7220 字节 EFZ 解出了两份 LabSW 配置。`[4860,5621)` 为全局 ACL，`[5644,6402)` 为物理接口 ACL。工具保留两者，`active` 为 `null`。判断哪份生效需核对设备回显。
