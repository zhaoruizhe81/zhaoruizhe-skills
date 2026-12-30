# F401 关节伺服实验交接 · 2026-12-30

对应 [TODO J1–J5](../../../TODO.md)。先跑下面两项复判。Windows 实验使用单独的扫描器副本。仓库 `02a894c` 尚未合入该修改，原始工程可直接用 Proteus 打开。此目录保留实验基线，后续输出另建目录。

## 从仓库根目录复判

```sh
D=build/stm32f401/joint-servo
mkdir -p out
clang -Wall -O2 "$D/src/check.c" -o out/joint-check
out/joint-check
python3 -BS prq.py wave "$D/base/Servo.pdsprj" --plan "$D/wave.json" --replay "$D/capture" -o out/joint-replay
```

每次 `wave` 使用新的输出路径。主机测试退出 0，AB 正序 +4、逆序 −4，2161 个位置往返、138304 次单比特翻转、越界、序号回绕、坏槽回退、清除均通过。简化模型目标 450、−365、0 得 449、−364、−1，不能据此推断实际负载特性。

### J1 的失败与对照

1. 未修改仓库复判在 `binding` 返回 3，`EVIDENCE.MISSING`，`工程回读不完整 Servo.pdsprj：U2 隐藏引脚存在导线指针 @ 99032`。入口为 `vendor/proteus-auto/core/lib_scanner.py:31,528,548`，严格检查在 `project_inspector.py:627`。保留该检查。
2. 在扫描器第 548 行观察嵌入记录。L293D 的 VS、VSS 均为 `ptype=7, pflag=110`，GND 为 `ptype=7, pflag=6`。单一可见标志无法同时描述三脚。扫描时的原始脚号字段存在复合值，封装脚号须再与真实库和 SDF 核对。
3. 临时副本为 `EXPLICIT_POWER_PINS` 加入 L293D 的 VS、VSS、GND，并且仅对该型号这三个 POWER 脚放宽标志匹配。同一输入复判退出 0，`cmp "$D/capture/wave.vcd" out/joint-replay/wave.vcd` 返回 0。VCD SHA-256 为 `0611d9eb0ba805ab1a4617d5414cecf06318e43b64a00bce7c408816108778a9`。这一步用于定位问题，正式修复应按脚名限定标志，补真正隐藏 POWER 脚的拒绝测试。未改仓库引擎。
4. 原先驱动器未显式供电，控制器运行但位置一直为 0。修正后按 `board.json` 将 U2.VS、VSS 接 5V，GND 接地，未用半桥输入和使能拉低。保持 MCU 3V3。Windows 上重新生成、加终端、采集分别使用以下命令。生成前把 `board.json` 和 `base/Joint.hex` 同放在新目录 `out/joint-input`，按 [AGENTS.md](../../../AGENTS.md) 设置环境。

```powershell
$d = 'build/stm32f401/joint-servo'
python prq.py compose out/joint-input/board.json -o out/joint-base/Servo.pdsprj
python prq.py instrument inject out/joint-base/Servo.pdsprj --plan "$d/term.json" -o out/joint-terminal
python prq.py wave out/joint-base/Servo.pdsprj --plan "$d/wave.json" -o out/joint-wave
```

## 证据与运行边界

- Windows，Proteus 8.17，STM32F401CCU6，HSI 16 MHz。`src/log.txt` 为 ARMCC 5.05 增量构建，0 错误 0 警告。三处 `Joint.hex` SHA-256 均为 `7a121fbec4cd556b5ef41fd8017441c893495eddf2bdd475d65e7ec9354ac52c`。请勿使用早期调试固件替换。
- `base/` 是采集前工程。`capture/` 含插桩工程、SDF、两组原始回调、VCD 与原始报告。报告中的 Windows 路径是采集时路径。`wave.json` 仅覆盖启动 0–260 ms，PA8/9 为 AB、PA6 为 PWM、PB8/9 为 EEPROM 时钟和数据、PA2 为 TX。原生回读、SDF 对比、采集和波形通过，`function=untested`。运动、欠压与重启由独立交互试验记录，不能从该短波形直接推出。
- `sim/Servo.pdsprj` 是带终端的交互工程。复制整个 `sim/` 到新目录运行，串口 9600 8N1。`frames/` 是 Windows 原屏的终端和 OLED 裁图，后缀 O 表示屏幕。未收录客户文件、配音素材或桌面全屏。
- `Joint.ioc` 与 `src/` 保留 CubeMX 配置、关键生成文件和自编代码，主循环加中断。这里只提供可运行 HEX 和应用源码摘录。重建时用 CubeMX 生成 MDK 工程，核对 `main.c` 的 `joint_run()`、USART2 初始化和 `stm32f4xx_it.c` 的 `joint_tick()`，把四份头文件加入 Inc。完整原工程留在本机该单 `output/Joint`，未复制第三方 HAL 工程树。

## 交互复现及后续变量

每步等待终端回显，观察仿真时钟。数字后按回车，Q、C、R 单字符立即处理。每组用独立副本，同组停止和启动之间保留工程窗口。

| 试验 | 操作及实测 | 裁图 |
| --- | --- | --- |
| 回零、正反向 | RV1 约 80%，空记录时低速寻零，手按 K1 模拟原点。给 450，稳定后 Q 得 449。再给 −365，Q 得 −364，即 −2 圈加 356° | [运动](frames/During.png)、[负角](frames/Minus.png) |
| 正角保存 | 独立运行至 449°，调低 RV1 至 ADC 1720。恢复电压仍锁定，停止再运行后恢复 449° | [锁定](frames/Locked.png)、[恢复](frames/Rest.png) |
| 负角保存 | −364° 时 ADC 1884，保存后恢复电压，停止再运行。REC 1，目标与实测均为 −364° | [保存](frames/Saved.png)、[读取](frames/Recall.png)、[屏幕](frames/RecallO.png) |
| 方向联锁 | 给 900，按 K3，给 1000。反向给 −900，按 K2，再给 −1000。分别出现 MAX STOP、MIN STOP，两次同向请求均为 LIMIT BLOCK | [联锁](frames/Min.png) |
| 清除 | C 后 R，收到 CLEARED、NO VALID FRAME，重新寻零。按 K1 后 HOME ZERO SAVED，Q 时位置 −10°，目标 0°，尚在修正 | [寻零](frames/Clear.png)、[校零](frames/Final.png) |

### 还需单变量验证

- **J2**　`src/control.h` 使用 90 PPR × 4、带符号位置和 10 ms PID。固定补偿在目标附近曾造成换向振荡，当前误差小于 18° 撤掉补偿，积分限幅，±1° 停止。分别切换补偿、积分，记录超调和稳定时间。制动时使能可保持高，需同时看 PB0/PB1、PA6 和 AB。
- **J3**　`src/bus.h` 与 `src/joint.h` 用 00、08 两个八字节槽，CRC-8、ACK 轮询和回读。每 500 ms 变化超过 5° 才写；ADC 低于 2300 触发制动及紧急保存。零偏固定 0。单独将 U3.WP 从地改接高电平，确保写入数据变化，观察回读不符、EE FAIL 与旧槽。尚无写失败实测。启动约 0.354 ms 曾报 STOP 建立时间警告，先只改变 GPIO 释放顺序复测。
- **J3**　恢复后再次运动偶发时钟推进缓慢。固定 HEX 和指令，比较首次启动、同窗口重启、关闭重开，记录仿真时间与墙钟比。仅同窗口停止再运行已验证。RV1 模拟 ADC 预警，未测实际电源保持时间或断电后轴移。
- **J4**　此前 USART2 无输出，单改 BRR 无效，保留 MSP 初始化后直接写 BRR=1667、CR1=0x200c 可工作。曾出现数字命令被当 Q、OLED 不更新，改用 `different()` 逐字节比较后恢复。尚未证明 HAL 或编译器有缺陷。分别固定其余变量做最小复现，检查接收缓冲、终止符、优化等级和屏幕尾部残字。PB6/7 是 OLED，不能用 PB8/9 的 EEPROM 波形代替屏幕应答。
