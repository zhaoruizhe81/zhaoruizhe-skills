# J6 / J7 · 关节预警、制动和供电保持预算

**两次高速试验均写入成功，最终轴位与保存值相差 +142°、−139°。** 控制器在制动初期取样，回读成功时轴还在动。供电维持到回读或串口确认，只解决这次快照的传输时间问题。失电后实际轴移、物理保持时间及页写中断后的内容均未测。

## 复判入口

从仓库根目录运行，Python 3.10+ 标准库即可。`-o` 指向新文件，终端打印摘要。`status=pass` 表示预警试验复现，供电余量和静止判据单列。预算不够仍保留测量结果。

```sh
python -BS scripts/review_power_loss.py -o out/power-loss.json
python -BS scripts/review_power_loss.py --capacitance-uf 6800 --current-ma 50 --esr-mohm 100 --warning-mv 3300 --minimum-mv 2800 --write-cycle-ps 10000000000 --dispatch-ps 6000000000 --cut-ps 15000000000 --cut-ps 17000000000 --cut-ps 37000000000
python -BS -m unittest discover -s tests -p 'test_power_loss.py'
```

追加单次 HOME 和紧急保存的其他采集，用 `--case 名称 路径/wave.vcd 685000000000`，可重复。第三项是**绝对预警时刻**，单位 ps。`--cut-ps` 是相对预警的截止延时。追加 VCD 只做信号判读，不绑定工程或原始回调。

```python
from pathlib import Path
from proteus_compose.digital_wave import read_vcd
from proteus_compose.power_loss import review, cutoff_sweep

signals, _, end = read_vcd(Path('build/run/forward/capture/wave.vcd').read_text(encoding='ascii'))
r = review(signals, 685_000_000_000, end_ps=end)
print(r['delayPs'], r['saveSpeed'], r['brakeDelta'], r['finalMinusSaved'])
print(cutoff_sweep(r, [15_000_000_000, 17_000_000_000, 37_000_000_000]))
```

`review(signals, warning_ps)` 省略终点时只用最后一个可见边沿。VCD 的末尾静默区没有补沿，省略 `end_ps` 可能导致 `settled=false`。此时 `finalPosition` 仅为窗口末值，`settledPosition` 和 `settleDelayPs` 留空。必需通道为 `HOME A B FWD REV PWM SCL SDA TX`。时间错误、缺相、紧急写入、回读或确认异常抛 `ValueError`。

## J6 · AB 与紧急写入

[复判脚本](../scripts/review_power_loss.py)直接读取 [save1](../build/joint/save1/capture/wave.vcd) 与 [cycle1](../build/joint/cycle1/cycle/wave.vcd) 的 VCD。这两次原始回调、工程与会话关系由 [review_joint.py](../scripts/review_joint.py) 另验。高速组采用 [forward](../build/run/forward/) 与 [reverse](../build/run/reverse/) 的 2 s 记录，两次均从 `j1/out` 原版固件及 `save` 接线生成。脚本逐项复核以下证据。

1. 重建 `input.txt`，核对 `bench.json` 内的输入、源工程、激励模型和采集报告摘要，检查 `wave.json`、原版 HEX、激励副本与实采副本固件。从原工程重建激励接线，比较工程成员。
2. 调用 `review_joint.replay`，在独立临时目录执行 `prq wave --replay` 同一 CLI 入口，重验 SDF、通道、四组 `group-*.raw`、模型和波形统计，按回调重建 VCD 并逐字节比对。临时目录退出后清理。
3. 对照 RX、HOME、MIN、MAX 逐沿输入。HOME 在 120–160 ms 按下，325 ms 发送 `900` 或 `-900` 加回车，685–855 ms 施加 LOW，890 和 1760 ms 各发送 `Q`。LOW 来自激励文件，VCD 未直接记录模拟电压。确认 ADC 串口值从 3276 降至 2 再回到 3276，恢复后仍为 LOCK、零 PWM 指令且告警锁存。复判接受符合阈值的读数，阈值为 2300 码。
4. [信号分析](../proteus_compose/power_loss.py)复用 [motion](../proteus_compose/motion.py) 和 [serial_memory](../proteus_compose/serial_memory.py)。以 HOME 后寻零反驱撤销的双低时刻为零点，正交四倍频每沿 1°。核对回零写入、约 500 ms 的定时保存和紧急保存，以及末次查询与 AB。紧急页取值须在制动双低、前一事务结束之后到写 START 之间实际出现，高速两组进一步要求与 START 当刻相同。

| 试验 | 预警 ms | 预警前 / 写 START 前速度 °/s | 预警 → 保存 → 末位 ° | 制动后沿数 / 净位移 ° | 制动至末沿 ms | 窗口末静止 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| save1 | 2600 | 0 / 0 | −364 → −364 → −364 | 0 / 0 | 0 | 860.000 |
| cycle1 | 925 | +42.706 / +42.706 | −83 → −83 → −79 | 4 / +4 | 291.206 | 102.757 |
| forward | 685 | +795.664 / +795.664 | +180 → +180 → +322 | 142 / +142 | 888.305 | 425.644 |
| reverse | 685 | −778.339 / −779.339 | −175 → −176 → −315 | 139 / −139 | 878.850 | 435.099 |

速度用最近 100 ms 中末两个 AB 沿的有符号计数差除以间隔估算，同时报告末沿年龄及 10 ms 平均速度。仅一个沿时瞬时估计为空，无沿时按编码器分辨率记静止。`cycle1` 的桥在反向驱动，AB 仍向正方向移动。`brakeEdges` 计累计路程，`brakeDelta` 计有符号位移，`finalMinusSaved` 为末位减回读值。制动要求 FWD、REV 双低和 PWM 持续高使能。最终静止要求此后连续至少 100 ms 无 AB 沿直至窗口末。已制动的 `save1` 从预警起计。末沿只标明最后一次跨过编码器刻度的时刻，机械停转时刻未知。

## J7 · 时序和截断

下表单位 ms，均从给定的预警起点计。`eventPs` 保留绝对时刻，`delayPs` 保留相对延时。内部 ADC 判决无探针，`detectionPs` 留空。运动中用双低响应给出检测上界，预警前已制动时用紧急写 START 作上界。`ALARM` 由主循环稍后置位，不用于计检测延时。

| 试验 | 检测上界 | 持续制动 | 页写 START | 页写 STOP | 就绪 ACK | 回读 STOP | TX 首沿 | 确认发完 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| save1 | 1.984701 | 已制动 | 1.984701 | 4.099888 | 14.327513 | 16.400513 | 16.520700 | 36.316325 |
| cycle1 | 1.036388 | 1.037138 | 1.089388 | 3.204576 | 13.432201 | 15.505076 | 15.625263 | 35.420888 |
| forward | 1.051388 | 1.051388 | 1.103826 | 3.224638 | 13.474763 | 15.553138 | 15.673325 | 35.468950 |
| reverse | 1.051388 | 1.051388 | 1.104388 | 3.225201 | 13.475326 | 15.551138 | 15.671325 | 35.466950 |

每次紧急写均有 38 次忙 NACK 后的就绪 ACK。`readyAck` 取成功轮询第九个 SCL 上升沿，`readyStop` 为该轮询的 STOP。核对槽位、序号、CRC、全部写 ACK、重复 START、读末 NACK 和八字节一致回读。`LOW VOLT SAVED` 必须晚于回读，并有随后低 ADC 的 LOCK 报告。确认结束用实采 LF 起始沿和 LF 内的边沿间距推算停止位末端。实测位宽 104.1875 µs，字节之间有空闲，整行历时 19.795625 ms。控制器内部比较完成时刻只可夹在回读 STOP 与 TX 首沿之间。

`cuts` 默认扫描各事件前后 1 ps 和同刻，截止同刻按未完成计。以四组原波形投影，8 ms 时页写已发出，15 ms 时已有 ACK 但尚未完整回读，17 ms 时均读回一致，37 ms 时均发完确认。**这只是对完整记录的时间截断**。提前截止代表证据不足，无法据此断言 EEPROM 已损坏、一定回退旧槽或半页仍有效。未对实物或仿真电源执行断电，`physicalPowerLoss` 和 `interruptedPage` 保持 `untested`。

## 保持模型与对照

`budget` 假设隔离后的单路电容恒流供电。默认参数只为让预算可复算，均未在板上测量。电容取有效值 2200 μF，恒流 50 mA，ESR 为 100 mΩ，预警时电容电压 3.3 V，最低工作电压假设 2.8 V。先扣除 5 mV 瞬时压降，再按下式向下取整。余量非正时保持时间取零。

```text
ΔV_μV = (warning_mV − minimum_mV) × 1000 − current_mA × ESR_mΩ
hold_ps = floor(max(0, ΔV_μV) × C_μF × 1000 / current_mA)
```

`observedCut` 将预算的 21.78 ms 投影到实际波形，四组回读均来得及，完整确认均来不及。`phases` 另按[控制循环](../build/stm32f401/joint-servo/src/joint.h)与[页写轮询](../build/stm32f401/joint-servo/src/bus.h)计算假设时序。

- 预警至下次 ADC 触发取 0、0.25、0.5、0.75、1 ms 五个相位，最后一个为右端极限。下一节拍读取前次转换，故再加 1 ms。假设节拍正常且转换按时完成。`dispatch_ps` 默认再留 6 ms 给主循环调度、显示或其他阻塞，属于假设，未测为上界。
- 每份记录分别取所有写入的最长页传输、最长轮询周期和最长回读段。忙等待取观察到的最长 STOP 至成功轮询 STOP 与假设内部写周期 10 ms 加两个最长轮询周期中的较大值，覆盖错过一次就绪及下次轮询。固件按 12 tick 超时，最早约 11 ms。预算达到 11 ms 时保守标记 `pollWithinTimeout=false`，即使电量足够也不给出保证通过的最小电容。
- 依次计算无前页和检测时恰有一整页待完成两种情况。检测、前页剩余时间和调度预留串行相加，再加紧急页传输、忙等待和回读。确认尾段复用本次回读结束到 LF 停止位末端的时间。`worst` 只表示这组参数和相位中的最长路径。四次实际预警都没有遇到前页忙写。

以 `forward` 为例，无前页且相位 0 时回读需 21.725250 ms，只余约 55 µs。相位 0.25 ms 时需 21.975250 ms，已超出约 195 µs。前页忙写且相位 1 ms 时回读需 37.450500 ms，确认需 57.366312 ms，分别至少需 3783 和 5795 μF 有效电容。将示例改为 6800 μF 得 67.32 ms，四组模型均能覆盖确认。即使换大电容，将写周期改为 12 ms 仍会触发轮询超时风险判据。

实板复验需同步记录真实预警、电源轨、复位、桥使能、AB、I²C 与 TX，测负载电流、有效电容和 ESR，按 MCU、EEPROM、稳压器和上拉电路各自的最低要求核定门限。RV1 的 ADC 码不能直接折算为电容电压。独立 5 V 电机轨、制动电流、反灌、温度和容差均未建模。还需分别在页写传输、内部忙写和回读阶段切电，重上电读取双槽原始内容，并用独立位置基准核对轴位。
