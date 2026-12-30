# 从器件库和现有工程取证

从含 `prq.py` 的目录运行。查询真实器件需要本地 Proteus 库。读取现有工程、直接添加仪表、解析网表、复判 `wave` 和 `probe` 记录只需 Python 3.10+ 标准库。按原图复判串口、GPIO 或示波器还需 Pillow。原生实采使用 Windows 交互桌面、Proteus 8.17.02、pywin32、Pillow 和 NumPy。先设置 `PROTEUS_HOME`，或用 `--pds` 指定 `PDS.EXE`。

所有 `-o` 都指向**新路径**。`instrument inject`、`instrument make`、`instrument apply`、`wave`、`probe`、`run` 使用目录，本页其余命令使用 JSON 文件。CLI 将 JSON 报告写到标准输出，包含文件摘要的报告应与原始证据一起保留。参阅[首批工具验收](../build/execution-tools/README.md)与[原生连续波形](../build/wave/README.md)。

## 根据观测执行下一步

用 `python prq.py run PROJECT --scenario SCENE.json -o NEW` 执行[场景](../examples/run/README.md)，`--replay ARCHIVE` 在标准库下从原始回调重新判读。数字引脚、串口、PWM、I²C 和 OLED 使用[同一组解码器](run-decode.md)。重启时保留工程窗口，分会话记录仿真时间。参阅[闭环原生验收](../build/run/README.md)。

## 查型号、引脚与模型

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python prq.py search STM32F401 --limit 5 --offset 0
python prq.py search STM32F401 --limit 5 --offset 5
python prq.py device STM32F401CC --package QFN50P700X700X60-49
python prq.py device RES --library "$env:PROTEUS_HOME\DATA\LIBRARY\DEVICE.LIB"
python prq.py device OLED12864I2C -o out/oled.json
```

`search` 按型号子串检索，忽略大小写，`'*'` 列出全部。`--library` 接受目录或单个 `.LIB`。`device` 需要唯一的完整型号。同名器件报 `DEVICE.AMBIGUOUS`，列出候选库，指定库后再查。查无型号报 `DEVICE.NOT_FOUND`。分清符号槽位与封装焊盘，尤其是未引出脚、复用脚和隐藏供电。模型声明、磁盘上存在同名文件、仿真中成功响应属于三种证据。

## 只读检查已有工程

```sh
python -S prq.py inspect build/native/terminal/f401-native.pdsprj
python -S prq.py extract build/execution-tools/combined/f401-native.pdsprj -o out/structure.json
```

`inspect` 适合查看版本、器件与仪表计数、固件引用和解析覆盖范围。`extract` 在 `result` 中另列器件属性与引脚、终端、发生器、网络、导线和结点。核对 `result.source.unchanged`、`coverage`、`complete` 和 `omissions`。遗漏记录含来源、偏移和原因。未知结构返回部分数据时退出 3，损坏容器或无效输入退出 1。

当前解析一张根图，读取 `ROOT.DSN`、`ROOT.CDB` 和工程、电源元数据，相关解包内容合计上限 64 MiB。无需安装源器件库。生成的网名和电源终端位号只在此次解析中用于定位。`rebuildable` 固定为 `false`，导出的 JSON 用于核查，不能直接作为 `compose` 的清单。

<a id="inject"></a>
## 给指定网络添加仪表

`instrument inject` 从完整回读的单张根图生成新副本。输入须为 `RELEASE=817`、`FILEVER=847`，且内嵌所用仪表符号和定义。先用 `extract` 确认 `result.complete`、`nets` 及 `components[].pins`。以下[计数器清单](../examples/wave/counter.inject.json)同时用网号、多单元器件引脚和普通引脚指定四路信号。

```sh
python -S prq.py extract build/general/out/counter/counter.pdsprj -o out/counter.json
python -S prq.py instrument inject build/general/out/counter/counter.pdsprj --plan examples/wave/counter.inject.json -o out/counter-probed
```

按[仪表清单](instruments.md)选择虚拟终端、示波器或被动 I²C 调试器，可一次添加多台。工具自动找留白并分支布线，保留原图已有仪表。工程只改副本的 `ROOT.DSN`、`ROOT.CDB`，复制可用的同目录固件。检查 `instrument.report.json` 的 `result.instruments[].targets`、`position`、`sdfRef` 和 `result.originalsUnchanged`。`checks.readback` 核对原器件、位置、属性、供电和加仪表后的完整网络。若固件缺失，接线结果仍可核查，仿真需先备齐固件。

在 Windows 加 `--verify`，重开新副本并导出逻辑 SDF。下例同时添加示波器和 19200 波特的虚拟终端。

```powershell
python prq.py instrument inject build/220/e1_key.pdsprj --plan examples/wave/e1_key.inject.json --verify -o out/key-native
```

离线复核用 `--sdf` 提供同一设计的留存网表，和 `--verify` 二选一。两种方式均核对完整器件、所有网络、仪表实例和参数。`checks.sdfComparison` 表示逻辑网表匹配，只有本次重开导出成功才会将 `checks.nativeSdf` 标为 `pass`。

```sh
python -S prq.py instrument inject build/220/e1_key.pdsprj --plan examples/wave/e1_key.inject.json --sdf build/wave/e1_key-injection/e1_key.SDF -o out/key-review
```

## 复现旧版固定布局与桌面操作

下面从[原始外设工程](../build/native/base/f401-native.pdsprj)生成一个带被动 I²C 调试器的副本。仪表种类、端点、基准网络及原生参数见[清单说明](instruments.md)。

```sh
python -S prq.py instrument make build/native/base/f401-native.pdsprj --plan examples/stm32f401/native/i2c-only.json -o out/i2c
```

默认 `--mode direct` 直接序列化 DSN 实例、导线及 CDB 记录，限制在已核验的 F401 基准和三种单仪表配置。可以换用 `terminal.json` 或 `scope.json`。`--mode template` 仅支持已保存的终端和示波器模板。二者都校验基准身份和清单，固件默认取同目录 `native.hex`。直接写入后的副本需独立重开，单凭文件生成不能判定本次原生网表通过。

在 Windows 设置 `PROTEUS_HOME` 后执行。第一条只重开、导出和比对。第二条从已有终端版本开始，按校准坐标放置第二台仪表、保存并重开。桌面配置绑定输入文件、清单摘要和客户区大小，换图、缩放或移动元件后须重新核对。

```powershell
python prq.py instrument apply out/i2c/f401-native.pdsprj --plan examples/stm32f401/native/i2c-only.json --companion out/i2c/native.hex -o out/reopen
python prq.py instrument apply build/native/terminal/f401-native.pdsprj --plan examples/stm32f401/native/i2c.json --profile examples/stm32f401/native/i2c.desktop.json --companion build/native/terminal/native.hex -o out/combined
```

另有两条只读路径。`review` 将逻辑 SDF 与清单比较，核对设计名、仪表参数、全部器件与网络，包括独立单脚网及电源。`study` 比较加入仪表前后的文件结构。核对新的直接写入工程时，请把 SDF 和同目录的 `instrument.report.json` 一同保留，查看 `result.sdfBound` 和 `checks.nativeSdf`。只有网表内容吻合，缺少关联该工程的重开记录时，独立验证仍为 `untested`。

```sh
python -S prq.py instrument review build/execution-tools/combined/f401-native.SDF --plan examples/stm32f401/native/i2c.json --design f401-native.pdsprj
python -S prq.py instrument study build/native/base/f401-native.pdsprj build/execution-tools/direct/i2c-only/f401-native.pdsprj --plan examples/stm32f401/native/i2c-only.json --sdf build/execution-tools/native/i2c-only/f401-native.SDF
```

<a id="wave"></a>
## 连续采集数字波形

`wave` 从未加入记录器的工程开始。准备好同目录固件，按[通道清单](../examples/wave/f401.json)指定目标。在 Windows 执行下列命令，工具自动生成副本、添加记录器、重开核对网表，再运行仿真。读取电平使用 [VSM 数字回调](../scripts/vsm/README.md)，无需从截图估计边沿。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python prq.py wave build/native/base/f401-native.pdsprj --plan examples/wave/f401.json --timeout 45 -o out/f401-live
```

| 清单字段 | 含义 |
| --- | --- |
| `schemaVersion` | 整数 `1`。 |
| `channels` | 1–256 个通道名到源工程网络的映射。每四路按声明顺序组成一组，最后一组允许不足四路。目标可用引脚、端子、网号或供电轨。`null` 与 `@LOCAL` 仅用于仪表清单。 |
| `startPs` | 绝对仿真起点，默认为 0。早于起点的事件用于确定窗口初值。 |
| `endPs` | 绝对仿真终点。两个时间均为整数皮秒，满足 `0 <= startPs < endPs <= 3600000000000000`。1 ms 等于 10⁹ ps。 |

`--timeout` 是启动仿真后等待采集结束的实际秒数，范围 1–7200，默认 45。模型从仿真零时刻开始记录，每组最多 100 万次回调。超过上限时缩短 `endPs`。每个回调的时间和四路状态保存在 `group-XX.raw`。`wave.vcd` 取同一皮秒的最后一次状态，保留低、高、未知和高阻四态。1 ps 是时间戳单位，实际边沿由 Proteus 的数字模型决定。模拟电压、驱动电流和物理波形需另测。

在任意支持 Python 的机器上复判留存记录，用原工程、原固件和同一份清单执行。

```sh
python -S prq.py wave build/native/base/f401-native.pdsprj --plan examples/wave/f401.json --replay build/wave/f401 -o out/f401-review
```

`wave.report.json` 的 `binding` 记录模型、工程副本、固件、SDF 与原始帧摘要。复判核对接线、组号、初值、时间顺序、结束标记和计数，重算 VCD 及统计。缺证退出 3，数据矛盾退出 1。`checks.waveform` 表示波形核验，复判时本次 `nativeSdf`、`execution`、`capture` 保持 `untested`。外设功能需另行判断，`checks.function` 保持 `untested`。

从 `result.summary.channels` 读取各通道的初值、末值、边沿数、各状态持续时间、脉宽和周期。频率与占空比只使用完整的上升、下降、再上升区间，未知和高阻会中断周期。无完整周期时返回 `null`。对 UART、I²C 等非周期信号，请直接按位解码 VCD。参阅[多通道对照和测试](../build/wave/README.md)。

## 复判桌面信号与读取单笔 I²C

`trace` 重新核对[原生桌面记录](native.md)或[示波器截图](instruments.md#scope)，将观察值、操作、单位和证据摘要写入 `result.events`。留存示例可按摘要找到配套文件。外部记录可指定 `--project` 和 `--scenario`，示波器指定 `--plan`。`continuous: false` 表示离散观测。没有绝对仿真时钟的示波图保留 `atUs: null`，仅按时基给出可测周期与脉宽。

```sh
python prq.py trace build/native/button -o out/button.json
python prq.py trace build/native/peripherals -o out/uart.json
python prq.py trace build/native/scope -o out/pwm.json
```

`probe` 使用单个被动 I²C 调试器。以下两次复判读取同一组原生记录，第一条取证成功，第二条要求写事务逐字节收到 ACK，按实测结果退出 1。

```sh
python -S prq.py probe build/execution-tools/probe/f401-native.pdsprj --plan examples/stm32f401/native/i2c-only.json --replay build/execution-tools/probe -o out/observe
python -S prq.py probe build/execution-tools/probe/f401-native.pdsprj --plan examples/stm32f401/native/i2c-only.json --replay build/execution-tools/probe --expect-ack -o out/require-ack
```

在 Windows 实采时去掉 `--replay` 及其参数，换新输出目录。工程需有一份同目录固件。工具在副本上先导出网表、验证调试器为被动监听，再启动仿真，通过 Windows 辅助功能接口读取调试器树节点，保留原图、SDF、`probe.trace.json` 和 `probe.report.json`。`--transaction` 选择从零起的事务序号，范围 0–127。`--timeout` 为等待记录的墙钟秒数，范围 1–60。事务内的时间按仪表仿真时钟报告，单位 µs。

当前只解码一笔 START 到 STOP 的完整事务，检查每个字节的八位和第九拍，树读取上限 4096 个节点。重复 START、截断和缺拍不补值。`--expect-ack` 仅适用于写事务，读事务尾字节可由主机发 NACK。复判将工程、固件、清单、原生 SDF、原图和树记录按摘要绑定。只采集而未声明断言时，NACK 是有效的观测结果。

## 机器可读结果

`prq.py` 的标准输出协议为 `protocolVersion: 1`。消费方先看 `command`、`exitCode`、`stage`、`status`，再读 `checks`、`diagnostics` 和对应命令的结果。每条诊断包含 `code`、`severity`、`stage`、`object`、`message`、`expected`、`actual` 与 `evidence`。不适用的期望值或实际值可为 `null`。告警可以与成功并存。原有快照、轨迹、原生仪表回执保持各自的格式。

| 退出码 | 状态 | 调用方处理 |
| --- | --- | --- |
| 0 | `pass` | 操作完成，按 `checks` 确认可支持的结论。 |
| 1 | `fail` | 参数、输入、证据绑定或断言有误，定位第一处差异。 |
| 2 | `untested` | 检查运行环境、库、桌面或输出路径。 |
| 3 | `untested` | 证据不足或存在未识别结构，核对遗漏和原始记录。 |

对旧版执行报告用 `diagnose`，只转换报告并保留原退出码，不会重新运行仿真。原报告置于 `result`，不会写回原件。

```sh
python -S prq.py diagnose build/execution-tools/native/terminal/instrument.report.json -o out/diagnostic.json
```
