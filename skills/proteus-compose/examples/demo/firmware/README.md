# 双轴演示固件的两次清洁重建

主轴 U1 用 [Master.ioc](Master/Master.ioc) 和 [Master.uvprojx](Master/MDK-ARM/Master.uvprojx)，从轴 U2 用 [Slave.ioc](Slave/Slave.ioc) 和 [Slave.uvprojx](Slave/MDK-ARM/Slave.uvprojx)。两个工程均相对引用 `../../App`。保留目录关系即可在 Keil 中分别打开。命令行从仓库根目录运行，只需 Python 3.10+ 标准库和仓库代码。

## 构建和复判

在 Windows 上准备 Keil MDK、ARM Compiler 5、STM32F4 设备支持及工程声明的 ARM CMSIS 4.5.0。重新生成工程时使用 STM32CubeMX 6.19.0 和已安装的 `STM32Cube FW_F4 V1.28.3`。示例从 PATH 查找两个可执行文件，未加入 PATH 时给变量直接赋本机完整路径。CubeMX 命令文件使用无空格的 ASCII 绝对路径，输出目录选短路径，每次换新目录。

```powershell
$uv = (Get-Command UV4.exe).Source
$cube = (Get-Command STM32CubeMX.exe).Source
python -BS scripts/demo_build.py --check
python -BS scripts/demo_build.py --uv4 $uv --cubemx $cube -o out/demo-A
python -BS scripts/demo_build.py --uv4 $uv -o out/demo-B
python -BS scripts/demo_build.py --review out/demo-A --compare out/demo-B
```

第一轮从两个 `.ioc` 各生成一次，再运行 [wire.py](tools/wire.py) 中的工程转换。第二轮直接用入库 `.uvprojx`。两轮都只复制六份应用文件和两组配置，逐端执行 `UV4 -r`，要求工具退出码为零、日志零错误零警告，且实际汇编、编译单元与对应目标一致。脚本解析 AXF 和 HEX 的 Flash 地址及字节，检查栈顶、复位入口和当前节点独有的 `MASTER READY UART` 或 `SLAVE READY UART` 启动串。两个目标均通过后才复制两份 HEX 到输出根目录。比较时按控制器核对原始 HEX 的 SHA-256。

在装有 Proteus 8.17 的环境按[仓库设置](../../../AGENTS.md)配置 `PROTEUS_HOME`。用第一轮实际生成的文件建图并回读。复判和 `--check` 也能在 Mac 上运行。

```powershell
python scripts/build_demo.py --firmware out/demo-A -o out/demo-board
python -BS scripts/demo_build.py --review out/demo-A --compare out/demo-B --project out/demo-board/Demo.pdsprj
python -BS -m unittest discover -s tests -p test_demo_build.py
```

`--project` 从根图回读 STM32F401CC、HSI 选择和 `PROGRAM`，要求 U1 指向同目录 `Master.hex`、U2 指向 `Slave.hex`，再比对两份文件摘要。D01 要另在原生窗口冷启动本轮三个文件，按 K1、K5、`G`、SW1、SW2、K6 复跑并记录运动和联锁。构建通过只确认文件和配置。

## 编译边界和引脚

| 目标 | 预处理宏 | 实际汇编与编译 | 启动与链接 |
|---|---|---|---|
| Master | `STM32F401xC,NODE=1` | `start.s`、`node.c`、`oled.c` | `Reset_Handler`、`link.sct` |
| Slave | `STM32F401xC,NODE=2` | `start.s`、`node.c` | `Reset_Handler`、`link.sct` |

两端共用 `node.h`、`control.h`。`host.c` 只供主机测试。`App/start.s` 建立向量表、设置 VTOR 并转入 `__main`，`App/link.sct` 将 `start.o` 的 RESET 段置于 Flash 首部。`App/node.c` 按复位态 HSI 16 MHz、AHB/APB1/APB2 无分频运行。SysTick 重载 15999，每 1 ms 执行控制。TIM3 的 PSC 为 15、ARR 为 999，PWM 为 1 kHz。`.ioc` 中的 HSE 25 MHz 是备用输入参数。`ProjectManager.TargetToolchain` 选择 MDK-ARM V5.32，实际编译器版本从各自的原生日志读取。

| 引脚 | 两端用途 |
|---|---|
| PA0、PA6、PB0、PB1 | 每个控制周期翻转 PA0，TIM3_CH1 输出 PWM，PB0/PB1 控制方向 |
| PA8、PA9 | 编码器 A/B 双沿中断 |
| PB6、PB7 | USART1 TX/RX，115200 8N1，交叉连接对端 |
| PA2、PA3 | USART2 TX/RX，9600 8N1，各端各自输出启动信息 |
| PA15、PB15 | 停机联锁输出、输入 |
| PB3、PB4、PB5、PB8 | 原点、限位、夹紧、松开，低有效 |
| PB9、PB10 | 夹紧请求、报警 |
| PA4、PA5、PA7、PB12 | 静默、坏校验、减载试验、制动试验输入 |
| PB13、PB14 | 仅主轴用作开漏 OLED SCL、SDA |

CubeMX 将 `Src/`、`Inc/`、`Drivers/`、默认启动文件等生成到 `work/cube/`。这些文件用于对照，保留在本次工作目录，仓库不收录 HAL、CMSIS 源码副本和 IDE 用户配置。脚本检查生成的 `main.c` 时钟树、定时器及串口参数，重设工程文件组、宏、包含路径、CPU、优化和链接选项。实际编译目录 `work/Master`、`work/Slave` 与生成树分开。应用用寄存器初始化 GPIO，`A(12)=0`、`B(12)=0` 关闭片内上下拉，输入由电路驱动或外部上下拉确定。`.ioc` 的输入上下拉描述所需空闲电平。`--check` 还静态核对应用中的关键寄存器赋值和 OLED 引脚，修改这些写法时一并复核 [检查代码](tools/wire.py)。

## 保留哪些证据

复判须保留每轮输出目录的所有根层文件，包括 `build.json`、两份 HEX、两份 `*-build.log`。重新生成时另有每端的 `*-cube.log`、`*-cube.ioc` 和 `*-wired.uvprojx`，后两项是生成配置和接回应用后的工程快照。可编辑的相对路径工程在 `work/` 内。`work/` 中的原始生成树、AXF、map 和工具控制台日志按需另存，用于定位启动问题。离线复判可省略 `work/`，此时不重做原生进程、生成代码和 AXF 比对。

`build.json` 的 `inputsLF` 仅对十份文本输入统一 CRLF 为 LF 后计算摘要。日志、生成快照和 HEX 保留原始字节。`targets.U1` 和 `targets.U2` 记录编译器、实际编译单元、固件摘要及控制器绑定。命令退出码 `0` 表示所选检查通过，`1` 表示输入、证据或核对失败，`2` 表示参数或执行异常。出错时保留本轮目录定位，下一次另选输出目录。
