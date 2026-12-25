# STM32F401CCU6 上的 FreeRTOS 调度实验

在 Proteus 8.17.02、HSI 16 MHz、ARM Compiler 5.05 update 1（build 106）下，使用 FreeRTOS-Kernel V11.1.0 的 RVDS/ARM_CM3 整数端口和 `--fpu=SoftVFP`。打开[双任务工程](../../../build/rtos/queue/f401-rtos.pdsprj)时保留同目录的 `rtos.hex`。两只 LED 变化很快，用 PB0…PB7 的波形判断任务是否执行。

**仅用于 Proteus 对照实验。** 上游移植层在该配置中没有进入首次 SVC。示例仅在首次 `svc 0` 前清 BASEPRI，保留临界区、`configASSERT` 和栈溢出检查。此前不启用应用外部中断，首个 SysTick 要晚于任务启动。此处提前解除屏蔽会改变中断进入时机，实物请使用官方端口并重新核对向量、优先级和中断时序。

## 复判已采集的数据

发布版遮盖了两张错误截图中的本机路径，保留仿真器日志正文、工程、固件和原始采集数据。

在仓库根目录执行。第一条从两组原生记录重建 VCD，第二条检查调度行为。输出目录使用新路径。

```sh
python -S prq.py wave build/rtos/queue/f401-rtos.pdsprj --plan examples/stm32f401/rtos/wave.json --replay build/rtos/queue/capture -o out/queue-replay
python -S scripts/review_rtos.py out/queue-replay/wave.vcd --mode queue
python -m unittest discover -s tests -p test_rtos.py
```

`wave` 的 `checks.capture` 只判断采集。`review_rtos.py` 接受 `probe`、`simple`、`queue` 三种标记协议，功能通过返回 0，波形不符返回 1。仅适用于本例固定的 0…62 ms 时间窗。回归逐组用同一基础工程配对应 HEX 复判，并核对固件、工程、计划摘要和重建的 VCD。发布版报告中的路径相对技能根目录。各组共用 `build/rtos/queue/f401-rtos.pdsprj`，复判其他组时将它与该组的 `rtos.hex` 放到同一新目录。

| 引脚 | RTOS 模式下的标记与判据 |
| --- | --- |
| PB0、PB1 | 高、低优先级任务每 5、10 ms 各翻转一次，含首次启动分别为 13、7 次 |
| PB2 | 在节拍钩子每 1 ms 翻转一次，窗口内共 61 次 |
| PB3、PB4 | 低优先级任务送出序号后忙等 6 个节拍。第 5、15、25、35、45、55 个节拍后，依次观察 PB0、PB4 抢占、PB3 数据校验成功。简单双任务组两脚保持低电平 |
| PB5、PB6 | 首次 SVC、PendSV 入口分别置高。启动顺序为 PB5、PB0、PB6、PB1，随后出现首个节拍。入口置高次数不能当作切换总次数 |
| PB7 | 断言、栈溢出、异常或数据错误时置高。此后诊断位可能改变 PB0…PB4，整段按失败处理 |

判据允许上电前 100 µs 内从高阻变为低电平，随后要求明确的数字电平。节拍基准为裸机约 0 ms、RTOS 约 0.25 ms，容差 0.1 ms。每组任务标记必须按序落在对应节拍后的 0.1 ms 内。裸机探针复用引脚，分别在第 2、4、6 拍验证 SVC、PendSV 和返回主循环。

## 实验矩阵

[证据目录](../../../build/rtos/)下每个子目录对应一行。15 组 HEX 用最终脚本重新构建，逐组与实测版本的 SHA-256 一致。默认参数为 `-Mode queue -Opt 2 -Startup unmask -Copy stock -Delay ticks`。同组对比只改变表中列出的选项。

| 目录 | 相对默认的参数 | 结果 |
| --- | --- | --- |
| `probe` | `-Mode core` | 裸机三个异常入口及返回均通过，不链接内核 |
| `simple` | `-Mode simple -Startup stock` | 上游原版，无 SVC 入口及节拍 |
| `priority` | `-Mode simple -Startup priority` | 单独将 SHPR2 写零，仍未进入 SVC |
| `masked` | `-Mode simple -Startup masked` | 显式写 BASEPRI 为 0x80，仍未进入 SVC |
| `unmask` | `-Mode simple` | 写零后进入 SVC，两个任务按期执行 |
| `queue` | 默认 | 4 字节发送与接收，6 次抢占及序号核对通过 |
| `zero` | `-Opt 0` | 同样通过 |
| `wide` | `-Mode wide` | 7 个 32 位字，覆盖写并窥读，约 5.283 ms 时 FAIL 置高 |
| `bytes` | `-Mode wide -Copy bytes` | 只换成 volatile 逐字节复制，6 次完整数据核对通过 |
| `runtime` | `-Mode simple -Delay runtime` | 对三目表达式调用 `pdMS_TO_TICKS`，低优先级任务仅翻转一次 |
| `constant` | `-Mode simple -Delay constant` | 分支内分别换算常量，再选择，低优先级任务翻转 7 次 |
| `cm4f`、`fp` | `-Mode cm4f` 或 `-Mode fp` | RVDS/ARM_CM4F，分别不加和加入 S16 浮点哨兵。两组均未完成采集，见[无哨兵日志](../../../build/rtos/cm4f/error.png)和[有哨兵日志](../../../build/rtos/fp/error.png) |
| `earlycm4f`、`earlyfp` | 上两组分别增加 `-EarlyFpu` | 在进入 C 运行库前启用 CP10、CP11，仍均未取得完整记录 |

`masked` 和 `unmask` 两份 Flash 映像只有 `0x08000118` 处的字节从 `80` 变为 `00`，`svc 0` 都在 `0x0800011E`。这是该模拟环境的对照结果。正常 Cortex-M 优先级 0 的 SVC 应高于该屏蔽阈值。参照 [FreeRTOS 排错指南](https://docs.freertos.org/Why-FreeRTOS/FAQs/Troubleshooting)、[Cortex-M 端口说明](https://www.freertos.org/Documentation/02-Kernel/03-Supported-devices/04-Demos/ARM-Cortex/RTOS-Cortex-M3-M4)和[首次 SVC 讨论](https://forums.freertos.org/t/prvportstartfirsttask-fails-at-svc-0/18288)。

宽队列与延时实验各自只确认对应写法的差异，尚未定位到特定运行库指令。硬浮点四组 `stage=sample`、退出码 3，无完整 VCD。原两组日志提示从 `0x20010010` 取指失败，现有证据不足以判断 VADD 或浮点上下文保存是否正常。

## 重新构建和采集

使用[上游内核源码归档](https://codeload.github.com/FreeRTOS/FreeRTOS-Kernel/tar.gz/dbf70559b27d39c1fdb68dfb9a32140b6a6777a0)，归档 SHA-256 为 `31e570365bc3feb7fbbfa36b93cbc4e2da22f4d02801a1b1513b0f25594f1cea`。解压后将包含 `tasks.c` 的目录传给 `-Kernel`，保留 LF。示例仓库只附[固件的内核许可](../../../build/rtos/FreeRTOS-LICENSE.md)。脚本检查端口摘要，调整后的源码只写入新输出目录。

在 Windows 交互桌面使用 PowerShell 7，按本机安装位置设定路径。重建时可按表追加选项，使用不同输出目录。

```powershell
$env:ARMCC_BIN = 'E:/Tools/Keil_v5/ARM/ARMCC/bin'
$env:PROTEUS_HOME = 'E:/Tools/Proteus/8.17'
./examples/stm32f401/rtos/build.ps1 -Kernel out/FreeRTOS-Kernel -Out out/rebuilt
Copy-Item build/rtos/queue/f401-rtos.pdsprj out/rebuilt/
python prq.py wave out/rebuilt/f401-rtos.pdsprj --plan out/rebuilt/wave.json -o out/queue-new --pds "$env:PROTEUS_HOME/BIN/PDS.EXE" --timeout 44
python -S scripts/review_rtos.py out/queue-new/wave.vcd --mode queue
```

要重新生成电路，可用 `python prq.py compose out/rebuilt/rtos.json -o out/fresh/f401-rtos.pdsprj`。重新采集时让对应 HEX 与工程同目录。历史复判始终使用原工程，重新生成的 ZIP 可能具有不同摘要。
