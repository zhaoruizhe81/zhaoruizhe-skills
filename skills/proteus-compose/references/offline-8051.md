# 离线 8051 固件测试 · 引擎选型、场景与双端验收

[目标](../GOAL.md#firmware) · [实施清单](../TODO.md#firmware) · [引擎对比](#engines) · [场景示例](#contract) · [验收表](#cases)

**M4a 已通过双端验收。** `simulate` 使用 uCsim 0.9.12 外部进程，Windows UCRT 构建附一行文件兼容补丁。见[引擎校准](../build/f0/README.md)、[换 HEX 实验](../build/f2/README.md)和[场景测试结果](../build/m4a/README.md)。其余引擎仅作资料对比。

## 1. 现有样例能说明什么

| 已核对的材料 | 对计划的影响 |
| --- | --- |
| [清单](../examples/e1_key/manifest.json)与[电气快照](../build/offline/220/e1_key.electrical.json) | U1 为 AT89C51，12 MHz。K1–K4 接 P1.0–P1.3，10 kΩ 上拉，按下接地。LED1–LED8 阴极依次接 P3.0–P3.7，低电平有效。方向按位序定义，图纸左右位置不参与判定 |
| [主固件源码](../examples/e1_key/firmware/e1_key.c#L13-L43)与[HEX](../examples/e1_key/firmware/e1_key.hex) | 16 条数据记录共 227 字节，地址 `0000–00E2`，第一行从 `00C7` 开始。复位处 `02 00 D7` 跳到启动代码。按地址装载，禁止照行顺序拼接。上电自检与 K1 开头相同，须等自检结束再测 K1 |
| [恒定固件](../examples/e1_key/firmware/constant.hex)与[原生采样](../build/README.md#上电采样) | 对照固件 20 字节，写 `P3=FE` 后原地循环。主组四帧为 `FF FE FD FB`，对照为 `FF FE FE FE`。这些离散点只核对启动趋势，尚无按键或完整周期实测 |
| [当前校验](../proteus_compose/ihex.py)、[清单结构](../proteus_compose/manifest.py#L118-L139)、[快照摘要](../proteus_compose/snapshots.py#L93-L96) | 构建和仿真均按地址解析 HEX，校验复位入口、重叠、越界和 EOF。仿真还核对引擎的 4 KiB 回读。清单 v1 限制顶层字段，场景独立存放。快照中的固件路径相同也可能换过内容，另算受测 HEX 摘要 |

**时序依据。** [AT89C51 数据手册](https://ww1.microchip.com/downloads/en/DeviceDoc/doc0265.pdf)给出 4 KiB 片内程序空间和端口特性。[Atmel 8051 硬件手册](https://ww1.microchip.com/downloads/en/DeviceDoc/doc4316.pdf)的 §2.4.1、§2.5、§2.9–2.10 说明经典 12T、读引脚和读锁存器的区别、Timer 0 计数模式。[Keil 格式说明](https://www.keil.com/support/docs/1584/default.htm)和[乱序记录说明](https://www.keil.com/support/docs/2217.htm)用于设计 HEX 测试。

[定时器代码](../examples/e1_key/firmware/e1_key.c#L4-L11)使用模式 1，`65536 − 0xD8F0 = 10000` 次计数。12 MHz 下每个机器周期 1 µs，定时器计数约 10 ms。主循环每 25 次更新一步，标称约 250 ms，另有轮询、重装和分支开销。连续两次采样相同且稳定键值改变才处理输入，按下到首次输出取决于按键相位。**每秒约 4 次状态变化，K3/K4 完整周期约 500 ms，频率约 2 Hz。** K1/K2 走完八步回到同一位约需 2 s。

<a id="engines"></a>
## 2. 哪些开源经验值得用

| 候选 | 已查到的原始依据 | 选择与待证事项 |
| --- | --- | --- |
| **首试 uCsim 0.9.12** | [启动与 HEX](https://github.com/danieldrotos/ucsim/blob/ucsim_0.9.12/docs/invoke.html)、[12T 模型](https://github.com/danieldrotos/ucsim/blob/ucsim_0.9.12/src/sims/s51.src/uc51cl.h#L124)、[时间步单位](https://github.com/danieldrotos/ucsim/blob/ucsim_0.9.12/docs/cmd_exec.html#L242-L263)、[端口实现](https://github.com/danieldrotos/ucsim/blob/ucsim_0.9.12/src/sims/s51.src/port.cc#L105-L149)、[外部置位](https://github.com/danieldrotos/ucsim/blob/ucsim_0.9.12/src/sims/s51.src/port.cc#L234-L270)、[Timer 0 模式 1](https://github.com/danieldrotos/ucsim/blob/ucsim_0.9.12/src/sims/s51.src/timer0.cc#L243-L276)、[VCD 波形记录及回放](https://github.com/danieldrotos/ucsim/blob/ucsim_0.9.12/docs/vcd.html) | 免 GUI，可由外部进程运行。默认频率为 11059200 Hz，须显式指定 `-t C51 -X 12000000`。先试命令分段推进、外部端口输入和连续波形记录。核实具体构建能否同时捕获所需信号，量出指令边界偏差。GPL，拟单独安装，暂不随仓库分发 |
| **备选 mcs51-emulator** | [端口回调](https://github.com/mohamedAziz-bousbih/mcs51-emulator/blob/319722e377710c3eeae160309d76d76cadf9b363/include/mcs51/mcs51.h#L115-L125)、[按键去抖及定时器测试](https://github.com/mohamedAziz-bousbih/mcs51-emulator/blob/319722e377710c3eeae160309d76d76cadf9b363/tests/test_examples.c#L189-L276)、[读改写测试](https://github.com/mohamedAziz-bousbih/mcs51-emulator/blob/319722e377710c3eeae160309d76d76cadf9b363/tests/test_instructions.c#L500-L535)、[MIT 许可](https://github.com/mohamedAziz-bousbih/mcs51-emulator/blob/319722e377710c3eeae160309d76d76cadf9b363/LICENSE) | 最接近本题的测试。按周期给出低电平区间，加入抖动和毛刺，核对每次输出的时间窗。需要 C 适配程序。其[自跳转停机判定](https://github.com/mohamedAziz-bousbih/mcs51-emulator/blob/319722e377710c3eeae160309d76d76cadf9b363/src/cpu.c#L801-L857)会影响 `constant.hex`，须验证能继续步进至窗口末尾 |
| **参考 emu8051** | [MIT 核心与精度说明](https://github.com/jarikomppa/emu8051/blob/5dc681275151c4a5d7b85ec9ff4ceb1b25abd5a8/README.md#L17-L26)、[SFR 回调及 tick 接口](https://github.com/jarikomppa/emu8051/blob/5dc681275151c4a5d7b85ec9ff4ceb1b25abd5a8/emu8051.h#L73-L111) | 可借鉴逐周期推进和读写回调。引脚在指令内部的精确变化不在其精度承诺内。首版不维护第三套接口 |

**场景和断言可单独借鉴。** 下列工具只提供设计经验，不列入 8051 运行依赖。

| 项目 | 借用的方法 | 本项目落点 |
| --- | --- | --- |
| [Wokwi Automation Scenarios](https://docs.wokwi.com/wokwi-ci/automation-scenarios) | `set-control`、`delay`、`expect-pin` 分开写，场景接口仍标为 alpha | 用可读键名描述动作。单次引脚读数只能说明一个时刻，流水灯需检查连续边沿 |
| [simavr 端口测试](https://github.com/buserror/simavr/blob/56ceb63de7a9529f24eddd3f5114c6a38fb3a1ae/tests/test_atmega168_ioport.c#L20-L66) | 分别处理输入注入和端口回调，测试中还说明某些外部写入未触发预期通知 | 指令已发送、实际电平、CPU 读值分别记录。遗漏输入回调时先诊断采集链 |
| [cocotb 时间模型](https://docs.cocotb.org/en/stable/timing_model.html) | 边沿触发时下游逻辑可能还没执行，时间步末尾再读稳定值 | 同一时刻先合并输入，再推进到可观测边界，最后读输出。明确时间分辨率，避免把刚发出的动作当作响应 |
| [Renode 测试接口](https://renode.readthedocs.io/en/latest/basic/renode-testing-api.html) | 分别判断限时到达、持续保持和闪烁的高低持续时间 | 将首响应、释放后保持模式、步间隔和完整周期分项报告，避免单个样点通过整条用例 |

## 3. F0 怎样决定选型

1. **固定环境。** [安装规则](https://github.com/danieldrotos/ucsim/blob/ucsim_0.9.12/src/sims/s51.src/Makefile.in#L22-L26)会安装 `s51` 和 `ucsim_i8051`，手册还使用 `ucsim_51`。在 Mac 与 Windows 各记录实际路径、版本、CPU、时钟及仿真时间读数。用原始 HEX 和单独的校准程序，不改受测固件。`step` 不带单位时按指令计数，明确使用仿真时间或经校准的周期数。
2. **校准 P1 与 Timer 0。** 令 P1 锁存值为 `FF`，单独拉低 P1.0。普通读取应得 `FE`，对 P1.1 取反后锁存值应为 `FD`。释放 P1.0 后读回 `FD`。用已知装载值检查溢出计数和轮询开销。uCsim 分别检查 `port1_pins`、`port1_odr` 和 `port1_value`，直接写 `P1` 会污染实验。
3. **校准采样。** 生成已知宽度的 P3 脉冲及同值重复写。首批目标是完整保留相隔 10 µs 的边沿，同值重复写不计作闪烁。用[读写事件断点](https://github.com/danieldrotos/ucsim/blob/ucsim_0.9.12/docs/cmd_bp.html#L16-L87)交叉核对 P1 读取和 P3 写入，确认观测操作没有改变测试输入。记录最小可辨间距，按键测试的输入调度和输出计时误差各以 1 ms 为上限。输入可分段注入，输出记录应全程连续。证据中断的时间段禁止补值。
4. **复测现有程序。** 运行自检、K2、无按键、恒定固件四组。只有观测覆盖预期变化窗口且输出保持 `FE`，才能据此判自检失败。若引擎提前停止且没有足够证据，该项记待验，后端未通过 F0。对照 Proteus 旧帧时按各自采样时间匹配，禁止从四帧拟合精确周期。

**实测修正。** 同一校准程序在两端均能保留相隔 10 µs 的两个边沿，时间戳比写指令结束早 1 µs。直接监视 `P1` 或设置 `break sfr r 0x90` 会让首读从 `FE` 变成 `FF`。改用 `port1_value`、`port3_value` 连续采样，并独立重放，在 `MOV A,P1` 后观察累加器。按下两次读到 `FD`，释放后读到 `FF`。见[校准与反例](../build/f0/README.md)。

<a id="contract"></a>
## 4. 执行与复判

```sh
python -S prq.py simulate examples/e1_key/manifest.json --scenario examples/e1_key/scenarios/k2.json --sim /path/to/ucsim_51 -o out/k2
python -S prq.py simulate examples/e1_key/manifest.json --scenario examples/e1_key/scenarios/k2.json --replay out/k2 -o out/k2-repeat
```

首次运行从 `--sim`、环境变量 `UCSIM_51` 或 `PATH` 中查找 `ucsim_51`，直接加载清单里的 HEX。`--hex` 可指定替代固件，`--electrical` 可复核同版电气快照。省略快照时只按清单映射数字端口。复判时保留相同输入，程序核对清单、固件、场景、快照、模型和轨迹摘要，再从 `trace.jsonl` 重新计算判定，无需启动引擎。只做无键自检也可使用[独立执行脚本](../build/f2/README.md)。

下面的精简场景只验前四步。[完整 K2 场景](../examples/e1_key/scenarios/k2.json)检查八步回绕，[静置对照](../examples/e1_key/scenarios/idle.json)检查自检后保持熄灯。字段定义见[场景 v1](../schemas/scenario.v1.schema.json)。

```json
{
  "schemaVersion": 1,
  "name": "k2_reverse",
  "durationMs": 3900,
  "actions": [
    {"atMs": 3000, "key": "K2", "state": "pressed"},
    {"atMs": 3100, "key": "K2", "state": "released"}
  ],
  "expect": [
    {"signal": "U1.P3", "fromMs": 2500, "untilMs": 3000, "holds": "FF"},
    {"signal": "U1.P3", "afterAction": 0, "firstWithinMs": 30,
     "sequence": ["7F", "BF", "DF", "EF"], "stepMs": 250, "toleranceMs": 5}
  ]
}
```

- 时间从复位开始，动作按整数仿真毫秒排序，保持区间左闭右开。`afterAction` 从 0 编号，响应时间从该动作**实际生效**起算。分别核对请求时间与生效时间，避免迟到的输入掩盖超时。轨迹以整数周期或带精度的原始刻度保存。
- 同一时刻的不同键一次合并，禁止同键冲突。按下表示外部拉低，释放表示撤去外部驱动。保留未操作位，检查 P1 引脚是否符合动作。可观测时附 CPU 读事件，禁止将计划动作回填为实测电平。若对消抖的断言需要读事件而缺失，保留待验。
- 序列从动作后第一次有效变化开始，逐项匹配。相邻值不得插入多余状态，重复写同值不计步。记录最后一步之后是否还有完整观察窗口。后续独立用例明确检查保持、回绕或下一次切换。
- `cycleSteps` 指定回到起点的步数。`periodsUs` 列出各完整周期，`frequencyHz` 按完整周期总数与总时间计算。只有已核实指令位置的示例固件才记录 P1 读取。`requireReads: true` 要求有对应采样证据，重编后程序变化可能使该项待验。
- 每次写新目录。冷启动保留 `run/console.log`、`run/pins.vcd`、`trace.jsonl` 和 `simulate.report.json`。报告包含输入摘要、时间基准、实际覆盖区间、每项预期与实测。`evaluation.firstDifference` 给出首次偏差、发生时刻和差异位。
- `checks` 下的 `offlineExecution`、`offlineInput`、`offlineFunction` 分别记录执行、输入和断言。已证实偏差记 `fail`，窗口缺失、输入未证实或信号未知记 `untested`。退出码 `0` 通过、`1` 无效输入或断言失败、`2` 运行环境异常、`3` 证据不足。原生 `execution` 和 `function` 保持 `untested`。

多段输入实测中，uCsim 0.9.12 启用 `set error memory on` 会在第二次定时推进时异常退出。场景执行保留默认内存选项，先检查指令范围和 4 KiB 回读，再核对各段 PC、指令数和时钟。每段允许最多 4 µs 指令边界误差，累计最多 50 µs。示例固件在 `0011h` 读取 P1，从 `0013h` 的累加器取值，避开会改变读取结果的 P1 寄存器监视。可复核[采样实现](../proteus_compose/simulation.py)。

<a id="cases"></a>
## 5. 四键八灯验收表

以下用例分别冷启动。四个单键均在 3000 ms 按下、3100 ms 松开，预设首响应 ≤ 30 ms、步间隔 `250 ± 5 ms`。实测首响应在 11.686–11.695 ms 之间。各场景均使用独立写定的预期值。

| 用例 | 施加条件 | 预期结果及判错点 |
| --- | --- | --- |
| 自检与静置 | 全程无按键，运行至 6 s | 复位 `FF`，接着 `FE FD FB F7 EF DF BF 7F FF`。2.5 s 至 6 s 一直为 `FF`，任何自行重启流水都失败 |
| K1 正向 | 单按 K1 | P1.0 拉低再恢复。`FE FD FB F7 EF DF BF 7F FE`，核对整圈与回绕 |
| K2 反向 | 单按 K2 | P1.1 拉低再恢复。`7F BF DF EF F7 FB FD FE 7F`，松开后继续，整圈方向正确 |
| K3 与 K4 | 两次独立运行 | K3 为 `AA 55 AA 55 AA`，K4 为 `00 FF 00 FF 00`。逐段核对高低时长与两个完整周期，保留[端口负载风险](offline-erc-svg.md#example) |
| 切换与长按 | 3 s 按 K1，3.1 s 放，6 s 按 K2，持续 1 s 再放 | 从正向切到反向起点 `7F`。长按期间不会每次采样都重启，松开后继续运行 |
| 组合与转单键 | 静置后同时按 K1、K2，100 ms 后仅释放 K2，再过 100 ms 放 K1 | P1 低四位 `F → C → E → F`。组合期间保持熄灯，稳定变成单键后启动 K1。另测同时松开，避免凭空产生单键 |
| 毛刺与消抖 | 静置后给 K1 一个 2 ms 短脉冲，再单独测试接触抖动及稳定按下 | 短脉冲有引脚变化且不足两次连续有效采样，保持 `FF`。抖动用例根据实际采样对齐，稳定后仅启动一次 |
| 故意错误 | 恒定固件、反向写成正向、定时减半各跑一次 | 自检停在 `FE`、K2 首个值错误、步间隔越界应分别命中对应断言。恒定固件的自检失败无需按键证据 |
| 证据缺口 | 屏蔽一次输入、截断轨迹、插入未知电平 | 受影响断言待验并标出缺口。完整轨迹中已证实的其他失败继续保留 |

两平台各从新目录运行三轮，逐组核对原始波形和复判结果。见[双端证据](../build/m4a/README.md)。离线数字结果不证明 LED 电流安全、实体开关接触特性或 Proteus 工程的真实按键行为。
