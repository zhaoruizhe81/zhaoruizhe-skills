# Windows 实机验收

`pkt-compose run` 用 Packet Tracer 本身执行通信测试。已实测 Windows 英文 PT 8.2.0.0162、Windows PowerShell 5.1、1920 × 1080 交互桌面。PT 9.0.1 只验证了离线读写。Windows 上的采集脚本使用系统自带 UI Automation，默认无需登记 IPC 扩展。

在仓库根目录安装 `python -m pip install -e .`。下列 `run` 示例在 Windows 交互桌面直接执行。使用 macOS 时按[跨机流程](#从-macos-调度)替换每条 `run`。所有路径均为示例，复跑使用新的运行目录。

## 三条执行路径

### 新建并验证断电恢复

```bash
pkt-compose doctor --target 8.2.0
pkt-compose build examples/basic-lan/plan.json -o out/lan
pkt-compose accept examples/basic-lan/plan.json
pkt-compose run examples/basic-lan/plan.json out/lan/basic-lan.pkt -o out/lan-run --cycle
pkt-compose diff examples/basic-lan/plan.json out/lan-run
pkt-compose package examples/basic-lan/plan.json out/lan-run -o out/lan.zip
pkt-compose package examples/basic-lan/plan.json out/lan-run --check out/lan.zip
```

`doctor` 要求安装版本唯一匹配、桌面已解锁且没有正在运行的 PT。请先自行保存并关闭已有工程。`run` 只操作新实例里的工作副本，执行时前台留给 PT。全程记录 PID、主窗口句柄、工程完整路径和文件摘要。初次打开要求空白窗口，保存和切换时核对本次副本。弹框不符、窗口变更、终端焦点丢失或文件未写入都会停止，保留工作目录和现场。

### 返修已有工程

下例将原稿中的 Peer 从 `192.168.47.12/24` 改为 `.22/24`。用 `out/lan/basic-lan.pkt` 作原稿，尚未生成时先执行上面的 `build`。`import` 带回原始身份供 `patch` 定位。另从题目规划生成核对标准，保留指向 Peer 的通信要求。

```bash
pkt-compose import out/lan/basic-lan.pkt -o out/source.json
python -c "import json,pathlib; p=pathlib.Path; d=json.loads(p('out/source.json').read_text(encoding='utf8')); next(x for x in d['devices'] if x['id']=='Peer')['ip']='192.168.47.22/24'; p('out/change.json').write_text(json.dumps(d),encoding='utf8')"
python -c "import json,pathlib; p=pathlib.Path; d=json.loads(p('examples/basic-lan/plan.json').read_text(encoding='utf8')); d['id']='repair'; next(x for x in d['devices'] if x['id']=='Peer')['ip']='192.168.47.22/24'; p('out/expected.json').write_text(json.dumps(d),encoding='utf8')"
pkt-compose patch out/lan/basic-lan.pkt out/change.json --dry-run
pkt-compose patch out/lan/basic-lan.pkt out/change.json -o out/repair.pkt
pkt-compose verify out/expected.json out/repair.pkt
pkt-compose run out/expected.json out/repair.pkt -o out/repair-run
pkt-compose accept out/expected.json out/repair-run
pkt-compose package out/expected.json out/repair-run -o out/repair.zip
pkt-compose package out/expected.json out/repair-run --check out/repair.zip
```

真实作业按[原稿返修](native.md)核对改动范围。不要把实测文件自动导入后直接当作题目要求。若为 PT 已保存的原稿，先依下节验证原生差异。

### 独立验收已有回存件

使用独立的题目规划和待验 `.pkt`，无需复用旧运行记录。示例输入是新建实验交付的 `saved.pkt`。将路径换为要验收的文件即可。

```bash
pkt-compose verify examples/basic-lan/plan.json out/lan-run/saved.pkt --resaved
pkt-compose run examples/basic-lan/plan.json out/lan-run/saved.pkt -o out/recheck --resaved
pkt-compose diff examples/basic-lan/plan.json out/recheck
```

新建稿默认精确核对。`--resaved` 只用于原生回存件，容许已知默认命令、原生配电设备、两像素以内的坐标偏移等。仍核对设备、物理口、地址、真实接线、启动配置、服务与 VLAN。模式记录在 `job.json`，收取时须保持一致。只想复核已有记录时直接执行 `diff PLAN RUN_DIR`。

## 从 macOS 调度

先确认 SSH 和交互桌面指向同一台 Windows。示例使用已有 SSH 别名 `xhkt` 和已创建的专用目录 `C:/Users/Public/pt-lab`。远端目录仅用无空格 ASCII 路径。传输依赖 `scripts/xfer.sh` 及其 [MSYS 工具](pt-gui-automation.md)。

1. 在 Mac 发送任务。返回 `stage=transferred` 和退出码 3，表示等待上机。

```bash
pkt-compose run examples/basic-lan/plan.json out/lan/basic-lan.pkt -o out/lan-run --cycle --host xhkt --remote-dir C:/Users/Public/pt-lab
```

2. 在 Windows MCP 对应的交互桌面执行返回 JSON 中的 `windows` 命令。该命令校验刚发送的 ZIP 摘要，解到独立目录，运行内置脚本并正常关闭它启动的实例。SSH 的后台会话不能操作桌面。只有 `CAPTURED` 表示采集包已写完。若出现 `STOPPED`，核对该任务的 `session.log` 和出错窗口。禁止重用旧任务覆盖记录。

3. 在 Mac 复用同一条命令，附加 `--collect`。核对结果后按上面的 `package` 步骤交付。

```bash
pkt-compose run examples/basic-lan/plan.json out/lan/basic-lan.pkt -o out/lan-run --cycle --host xhkt --remote-dir C:/Users/Public/pt-lab --collect
pkt-compose doctor out/lan-run/doctor.json --target 8.2.0
```

离线转运时省去 `--host`，改用 `--prepare --remote-dir C:/Users/Public/pt-lab`。把 `archive` 指定的任务包传到该目录，按第 2 步运行。将生成的 `result-<任务号>.zip` 传回本机。收取命令保留规划、工程、运行目录和原来的 `--cycle`、`--resaved` 选项，将 `--prepare` 换为 `--collect 本地结果包路径`。归档只接收本次任务预期的文件名、数量和大小，缺失、重复、越界、错任务会停止。

## 如何读结果

- 首次打开 `first` 后保存并回收 `saved.pkt`。按同一份字节新建不同路径的副本，切换工程重新加载，再执行 `reopen`。`--cycle` 另外点击 Power Cycle Devices 并确认复位后执行 `cycle`。每轮独立采证。重开指重新加载工程，进程保持不变。
- 同一时间只向一个终端发送命令。拓扑最多等待 30 秒，前三次用 PT 快进，最终按两倍有线链路数检查可见端点和红橙灯。动态地址与 OSPF 邻居各最多检查四次。终端等待本次完整回显最多 35 秒，允许通信最多两次尝试，保留每次结果。计时和快进本身不证明网络可用。
- `accept PLAN` 生成用例。`accept PLAN RUN_DIR` 与 `diff PLAN RUN_DIR` 按外部规划重算。复核读取 `job.json`、`input.pkt`、`session.json`、`doctor.json`、`saved.pkt` 及逐轮原始 JSON 和 PNG，忽略旧 `review.json` 的结论。检查任务标识、时间、窗口、文件摘要、截图内的记录标识及命令回显。这些关联能查出误放、错轮和缺件，不能抵抗全套原始证据被有意伪造。
- `PASS` 退出 0，`FAIL` 退出 1，参数或执行错误退出 2，`UNKNOWN` 退出 3。`delivery_ready=true` 才可进入[交付复核](delivery.md)。人工复查保留原始输出和同轮窗口截图，按[手动流程](verification.md)记录未覆盖项。人工材料不能自动把未知项置为通过。

正式自动采集使用英文 UIA 终端和设备窗口截图，点击前核对控件与画布位置。支持具备明确目标的 ICMP、DHCP 取址、OSPF 邻居和符合[隔离要求](acceptance.md)的命名 ACL。HTTP、FTP、DNS 等应用层业务仍需另测。画布外设备、非英语界面、其他缩放及多实例不在此次实测范围。可选的 [IPC 探针](pt-ipc.md) 独立于正式采集。
