# STM32 工具链最小验证工程

[mdk/Fixture.uvprojx](mdk/Fixture.uvprojx) 使用仓库自有的 Cortex-M4 启动汇编和链接布局，目标芯片为 STM32F401CCU6。两个 Keil 目标都从同一个 `startup.s` 构建，故意采用同一个输出名 `fixture`，以验证两轮能否区分产物。`SysTick` 和 `FreeRTOS` 各生成不同的变体标记和一个不同的寄存器地址常量。它们只用于验证构建和身份交接，各自以自循环结束。

从仓库根目录运行，按安装位置调整 `$uv`，用已存在的 ASCII 路径作 `$scratch`。

```powershell
$uv = 'E:/Tools/Keil_v5/UV4/UV4.exe'
$scratch = 'C:/Work/temp'
$src = 'examples/toolchain/mdk'
python scripts/build_mdk.py mdk --uv4 $uv --source-root $src --project "$src/Fixture.uvprojx" --target SysTick --device STM32F401CCU6 --variant systick-fixture --scratch $scratch -o 'out/构建 SysTick'
python scripts/build_mdk.py mdk --uv4 $uv --source-root $src --project "$src/Fixture.uvprojx" --target FreeRTOS --device STM32F401CCU6 --variant freertos-fixture --scratch $scratch -o 'out/构建 FreeRTOS'
python scripts/build_mdk.py verify --firmware 'out/构建 FreeRTOS/firmware.hex' --identity 'out/构建 SysTick/toolchain.report.json' --device STM32F401CCU6 --variant systick-fixture -o out/verify-mismatch
```

最后一条刻意交换两轮 HEX，应以状态 `1` 退出，失败阶段为 `firmware-identity`。原生 Keil 工程使用 ARM Compiler 5 和 STM32F4xx_DFP 2.16.0。CubeMX 新建、已有 `.ioc` 重生成与 Proteus 运行副本的步骤见[工具链说明](../../references/toolchain.md)。

无原生工具时运行 `python -B -m unittest discover -s tests -p test_toolchain.py`，可检查文件隔离、校验报告、旧产物、变体、工程绑定、额外构建命令以及真实子进程超时。

## Windows 实测

实测使用 STM32CubeMX 6.19.0、STM32CubeF4 1.28.0、Keil UV4 5.14.2.1 和 ARM Compiler 5.05 update 1 build 106。各次 `toolchain.report.json` 见[工具链报告](../../build/native/toolchain/)。

| 实测 | CLI / 原生退出状态 | 产物 SHA-256 |
| --- | --- | --- |
| 从 `STM32F401CCU6` 新建，中文输出路径 | `0 / 0` | `Portable.ioc` `d8585028acb19700da1dcb8e68f9aa6ad76b7dffc7b288f6855e9c5caad99d13` |
| 用上一步 `.ioc` 再生成 | `0 / 0` | `FromIoc.ioc` `6561fa774ce5386cdc265534f751c7bfd1df8ae262b0cb57d8c13fa86841d0cf` |
| 复制 `Portable` 中的生成源码，加入 `cube-fixture` 标记后用 Keil 真编译 | `0 / 0`，零错误、零警告 | `firmware.hex` `ccf293d6d0619a1b66360c3871400fdeee11d8673d9a7ba7cf0c2291d3cdd37f` |
| 重建 `SysTick` | `0 / 1`，零错误、一条警告 | `firmware.hex` `5a7cef2a9a62282157990bf8b944fc3942395fba70694705a43816d8d8db3b94` |
| 重建 `FreeRTOS` | `0 / 1`，零错误、一条警告 | `firmware.hex` `1b7ae0348cf1a71c0f3b1cd7ff4a8046fa13b69a96ef414ea4bd86721c1e2472` |
| 核对 `SysTick`，再替换为 `FreeRTOS` 的 HEX | 分别 `0`、`1` | 错配在 `firmware-identity` 阶段被拦截 |

将生成工程接入变体验收时，在 CubeMX `USER CODE BEGIN PV` 区声明 `static volatile const char toolchain_identity[] = "PROTEUS_VARIANT=cube-fixture";`，并在 `main()` 的 `USER CODE BEGIN 1` 区加入 `(void)toolchain_identity[0];`。实测该引用让标记保留在 HEX 的 Flash 装载数据内。
