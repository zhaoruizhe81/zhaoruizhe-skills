# STM32 固件构建与运行副本

从仓库根目录运行 `python scripts/build_mdk.py --help`。入口独立于 `prq.py`，在 Python 3.10+ 下使用标准库。Windows 原生构建需要已安装的 STM32CubeMX、Keil MDK、目标所用 ARM 编译器及设备包。`verify` 与 `prepare` 可在 Mac 或 Windows 运行。

| 子命令 | 输入 | 成功产物 |
| --- | --- | --- |
| `cubemx` | `--ioc` 或 `--mcu` | `generated/` 中的 `.ioc`、MDK-ARM 工程、初始化代码和相对路径下的依赖 |
| `mdk` | 完整 `--source-root`、`.uvprojx`、精确目标、芯片、变体 | `firmware.hex` 和构建日志 |
| `verify` | HEX、其构建报告、预期芯片和变体 | 固件身份复核报告 |
| `prepare` | `verify` 的全部输入、已发布 `.pdsprj`、Proteus Compose 发布报告 | `run/` 中的一对工程与固件，报告中的 `runProject` 指向可打开的副本 |

每轮使用尚不存在的 `--out`。`cubemx` 和 `mdk` 可用 `--scratch` 指定已存在、路径无空格的 ASCII 暂存目录，以便兼容旧工具。源码根目录、原始 `.ioc` 的路径和最终输出目录可含中文与空格。Keil 副本保留源码内部的相对目录和文件名，其编码兼容性由所用编译器版本决定。Proteus 工程绑定的 HEX 裸文件名用 ASCII。源码树之外的项目级引用、符号链接和联接点会报错。使用自有或可信源码和工具安装，构建隔离约束不等同于操作系统沙箱。

## 生成 CubeMX 配置与工程

`--mcu` 接收完整芯片料号并使用 CubeMX 的默认外设配置。已有引脚、时钟或中间件配置时，用 `--ioc` 指向它。生成从 `.ioc` 快照重新开始。`--name` 设置输出项目名并采用 MDK-ARM V5 工具链。固件包预先装好，`--firmware-package` 可显式指定其已存在的目录。

```powershell
$cube = 'C:/Program Files/STMicroelectronics/STM32Cube/STM32CubeMX/STM32CubeMX.exe'
python scripts/build_mdk.py cubemx --cubemx $cube --mcu STM32F401CCU6 --name Board --scratch C:/Work/temp -o 'out/生成 Board'
python scripts/build_mdk.py cubemx --cubemx $cube --ioc '配置/已有时钟.ioc' --name Board --scratch C:/Work/temp -o 'out/重新生成 Board'
```

Windows 上使用 CubeMX 安装目录自带的 JVM，以实际生成进程为超时和退出状态的依据。生成脚本固定，使用 `noFirmwareDownload`，不加载配置中的用户脚本。发布前核对 `.ioc`、`main.c` 和 MDK 工程引用。CubeMX 6.19 在部分配置写入暂存绝对路径和重复源文件组时，会将本轮绝对路径还原为相对引用，只移除内容完全相同的重复组。这些调整的计数见 `generatedPaths`。

## 编译与固件身份

`mdk` 将源码和工程复制到新暂存目录，只保留精确匹配的目标。用固定的 `UV4 -r ... -t ... -o ...` 重建。构建输出和列表文件写入新目录，历史 HEX、AXF 和对象文件不会进入副本。工程须已经启用 `Create Executable` 和 `Create HEX File`。用户构建命令、自定义编译命令和二次参数文件会报错。成功要求从原生日志读到零错误，并在本轮目录取得符合目标芯片内存范围和复位向量的 Intel HEX。原生退出状态 `1` 可代表带警告的成功构建，报告同时记录其原始状态和警告数。

固件中保留一个 NUL 结尾的 ASCII 字符串，例如 `PROTEUS_VARIANT=systick` 或 `PROTEUS_VARIANT=freertos`。由对应编译分支写入，并提供实际代码引用或用链接器保留所在段，避免链接优化剔除。一个 HEX 中可以有同一标记的重复副本，互相矛盾的标记会报错。应将变体名与预期配置一起指定，构建报告记录芯片、目标、源文件摘要、原始 HEX 摘要和烧录地址及字节摘要。该标记可区分编译变体，运行时使用了哪种调度机制仍需运行证据。

```powershell
$uv = 'E:/Tools/Keil_v5/UV4/UV4.exe'
$src = 'examples/toolchain/mdk'
python scripts/build_mdk.py mdk --uv4 $uv --source-root $src --project "$src/Fixture.uvprojx" --target SysTick --device STM32F401CCU6 --variant systick-fixture --scratch C:/Work/temp -o 'out/构建 SysTick'
python scripts/build_mdk.py verify --firmware 'out/构建 SysTick/firmware.hex' --identity 'out/构建 SysTick/toolchain.report.json' --device STM32F401CCU6 --variant systick-fixture -o out/verify-systick
```

当前固件检查复用仓库 STM32F103C8T6 和 STM32F401 的 Flash、SRAM 及启动检查。MDK 设备包内的型号允许最后一位为 `x`。通过 `verify` 还须匹配成功构建报告中的设备、变体和全部固件摘要。重新导出或格式化 HEX 即使保持烧录字节一致，原文件 SHA-256 变化仍会报错。

## 准备 Proteus 运行副本

让 `prq.py compose` 使用本轮 `firmware.hex` 发布工程。用发布目录内的 `.pdsprj`、HEX、同名 `.report.json` 与 `mdk` 产生的 `toolchain.report.json` 检查完整交接。工程报告的 `publish`、`readback`、工程摘要和同名固件摘要均须匹配。这样可以用包含 HEX 绑定检查的 Compose 回读证明供运行的文件组合。

```powershell
python scripts/build_mdk.py prepare --project out/deliver/board.pdsprj --receipt out/deliver/board.report.json --firmware out/deliver/firmware.hex --identity 'out/构建 SysTick/toolchain.report.json' --device STM32F401CCU6 --variant systick-fixture -o 'out/运行副本'
```

开窗或采集前读取报告中的 `runProject`。`artifacts` 的键相对报告所在目录，值为 SHA-256。运行目录仅包含两份已核对文件，可和后续截图、录屏记录共同索引。报告记录构建的 `buildRunId` 和输入工程、固件、报告的摘要。

## 退出状态和日志

`0` 为所请求阶段通过，`1` 为输入或产物校验失败，`2` 为工具、环境或超时错误，`130` 为中断。已存在输出目录、无可写输出位置或参数解析错误由标准错误说明。成功创建输出目录后，`toolchain.report.json` 记录阶段、退出状态、输入、产物和失败原因；运行外部工具时还记录参数、实际退出状态和耗时。MDK 原生日志另存为 `mdk.build.log`，两个工具的标准输出和标准错误合并保存。默认工具超时 120 秒，上限 300 秒。暂存目录限 96 MiB，工具日志保留上限 4 MiB。

[最小双目标验收工程](../examples/toolchain/README.md)
