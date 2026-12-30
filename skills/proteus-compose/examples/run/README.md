# 按仿真时间执行 JSON 场景

`prq.py run` 每次读取仿真器给出的新信号，等条件满足才发下一条指令。场景只指定网络、时间和判据。按钮、串口、数字电平和滑端电压都由工程副本内的模型施加，无需指定屏幕坐标。

## 从原始记录复判

在仓库根目录用 Python 3.10+ 运行，输出目录每次换新。复判只用标准库。

```sh
python -BS prq.py run build/220/e1_key.pdsprj --scenario examples/run/e1.json --replay build/run/e1 -o out/run-e1
python -BS prq.py run examples/stm32f401/joint/reliable/Servo.pdsprj --scenario examples/run/recovery.json --replay build/run/recovery -o out/run-recovery
```

打开输出目录的 `report.html`，逐步检查仿真时间、串口和各段波形。`report.json` 中的 `result.steps[].evidence` 指向满足条件的最后一个事件或超时前的相关观测。复判重建接线并从回调重算，`nativeSdf` 和 `execution` 保持 `untested`。[八组验收记录](../../build/run/README.md)列出其余输入工程。

## Windows 实采

使用交互桌面、Proteus 8.17.02、Python 3.10+、pywin32、NumPy 和 Pillow。`--pds` 可指定 `PDS.EXE`。输入为 `extract` 能完整回读、内嵌所需仪表符号的 8.17 单张根图，固件在工程旁。以未加采集模型的原件为输入。现场运行时给副本布线、核对原生网表，再运行仿真；只有导出图纸和控制仿真窗口需要桌面。不要在执行期间操作该副本。

```powershell
$env:PROTEUS_HOME = 'E:\Tools\Proteus\8.17'
python prq.py run examples/stm32f401/joint/reliable/Servo.pdsprj --scenario examples/run/recovery.json -o out/native-recovery --timeout 600
```

`--timeout` 是每个会话的墙钟上限，默认 600 秒，范围 1–7200。场景内的 `timeoutMs` 是每条条件的仿真时间上限，默认 2000 ms，可逐条覆盖。`tickMs` 是闭环交互间隔，整数 1–100，默认 5。数字边沿另以皮秒记录，窄脉冲可在两次交互之间被观察。达到条件后最早在下一次交互时下发动作，动作执行期间的应答也保留。`restart` 在同一个 Proteus 窗口停止再运行，各段仿真时钟从零开始，外部输入恢复初值。关闭重开、切断真实供电可能得到不同的存储内容。

## 写场景

从 [8051 按键](e1.json)、[F401 外设](f401.json)或[位置恢复](recovery.json)改起。`schemaVersion` 固定为 `1`，`channels` 把名称映射到原图的 `位号.引脚` 或 `extract` 网络标识，最多 256 路。`inputs` 的 `pin` 和 `decoders` 的引脚字段都引用通道名。禁止驱动供电轨或向同一网接入两个驱动。接入前检查原电路的输出方向与电压范围。

| 输入类型 | 步骤 | 行为 |
| --- | --- | --- |
| `button` | `{"press":"K1","durationMs":40}` | 默认低有效，结束回到相反电平。高有效设 `active: 1`。 |
| `digital` | `{"drive":"limit","value":0}` | 可设 0、1、`"z"`。`idle` 默认 1。释放后电平由外部网络决定。 |
| `serial` | `{"serial":"450\r","input":"RX"}` | 默认 RX、9600 8N1，支持 `baud`、5–9 数据位、奇偶/固定/无校验及 1 或 2 停止位。每字符取字符码，须能放入数据位。 |
| `pot` | `{"setPot":"RV1","value":40}` | 以 1 Ω 等效源在滑端施加满量程的 40%，下一次交互核对电压。`fullScaleMv` 默认 3300，`toleranceMv` 默认 20。原电位器阻值和旋钮位置保持不变。 |

最多 64 路数字输入和 16 路模拟激励。数字输入核对驱动回调和对应网络在各驱动区间中点的电平。滑端初次设置前保持断开。VCD 表示数字电平，模拟实测值见 `events.json` 中的 `voltage`，单位 V。

`steps` 依次执行。`{"action":"start"}` 可置于首步，`{"delayMs":90}` 延时，`{"action":"restart"}` 新开一段，`{"screenshot":"recovery.png"}` 请求暂停并导出画布与时间栏。`requestedPs` 是请求时刻，真实暂停时刻另看 `screenshots/clock-recovery.png`。截取的是原生图纸可导出区域，目标器件可能不在画面内。

| 等待或断言 | 判据 |
| --- | --- |
| `{"waitFor":"SEEK HOME"}`、`{"expect":"INTERLOCK"}` | 匹配串口子串。两种写法均等待至成功或超时，可用 `source` 限定解码器。 |
| `{"expectPosition":450,"tolerance":2}` | 串口 POS 字段在闭区间 448–452。独立角度传感器需另接信号。 |
| `{"regex":"ADC (\\d+)","value":3276,"tolerance":2}` | 使用捕获组核对数值。需要完整字段时在正则中写清终止符。 |
| `{"gpio":{"FWD":0,"REV":0}}` | 同一时刻满足全部电平。也可写单路 `{"gpio":"K1","value":0}`。 |
| `{"i2c":{"address":60,"index":-1,"ack":false}}` | 7 位地址 0x3c 的地址字节收到 NACK。数据字节索引从 0 开始。 |
| `{"oled":"POS 449 SET 449","row":0}`、`{"pixel":{"page":0,"x":1,"byte":0}}` | 核对总线写入后的字模或页内列字节。实际屏幕另用图像验证。 |
| `{"pwm":"motor","frequencyHz":50,"frequencyToleranceHz":0.01}` | 等待一个完整周期，也支持 `dutyPercent` 和 `dutyTolerancePercent`。 |

事件按仿真时间消费，已越过的串口或屏幕事件不再用于后续断言。等待上电文本时应先匹配文本再发送查询。GPIO 可匹配当前保持值。详见[协议、字模与像素](../../references/run-decode.md)。

退出码 0 表示本场景列出的检查通过，1 表示输入或证据矛盾、观测与预期不符，2 表示文件或环境异常，3 表示缺证。等待超时先查 `evaluation.firstDifference`。采集意外中断时只保留已有文件和错误报告，缺少 `END` 的记录不可判为完成。
