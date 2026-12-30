# J14 · 运行中与离线共用的数字解码器

[`Decoder`](../proteus_compose/run_decode.py) 只用 Python 标准库。传入顶层 `decoders` 的值，每个名称成为事件的 `source`。引脚字段填累计通道名。GPIO 直接查看相应通道在当前时刻的最后一个电平。

```json
{
  "decoders": {
    "console": {"type": "uart", "pin": "TX", "baud": 9600, "dataBits": 8, "parity": "none", "stopBits": 1},
    "memory": {"type": "i2c", "scl": "SCL", "sda": "SDA"},
    "wire": {"type": "i2c", "scl": "OSCL", "sda": "OSDA"},
    "screen": {"type": "oled", "scl": "OSCL", "sda": "OSDA", "address": 60},
    "motor": {"type": "pwm", "pin": "PWM"}
  }
}
```

## 时间与事件

```python
from proteus_compose.run_decode import Decoder

d = Decoder({"console": {"type": "uart", "pin": "TX", "baud": 1_000_000}})
channels = {"TX": [[0, "1"], [100, "0"], [9_000_100, "1"]]}
assert d.update(channels, 9_500_099) == []
assert d.update(channels, 9_500_100) == [
    {"ps": 9_500_100, "source": "console", "kind": "uart", "value": "\x00"}
]
assert d.update(channels, 10_000_000, final=True) == []
```

每根线从初值开始，按整数皮秒严格递增追加 `[ps, level]`。电平取字符串 `"0"`、`"1"`、`"x"`、`"z"`。同一根线同刻的多次回调须先取末态，可复用 [`parse_group`](../proteus_compose/wave_raw.py)。不同线同刻的变化一起判读。

`now_ps` 表示所有通道截至该时刻（含）的变化均已到齐，后续更新须保留已消费的前缀。每根线有独立游标。预载离线全量数据时，只检查下一条时间戳是否超界，不取未来电平。UART 在没有新边沿时也会推进到当前采样点。重复调用只返回新增事件，按 `ps` 排序，同刻按配置顺序返回，末尾诊断排在采样事件之后。离线一次调用 `Decoder(plan['decoders']).update(channels, end_ps, final=True)` 即可。

| `kind` | `ps` 的含义 | `value` |
| --- | --- | --- |
| `uart` | 最后一个停止位的采样点 | `chr(数据值)`，保留回车、换行和 NUL |
| `i2c` | 第九个 SCL 上升沿 | `{"address":60,"read":false,"index":-1,"byte":120,"ack":true}` |
| `pixel` | 显存数据获 ACK 的时刻 | `{"x":0,"page":2,"byte":127}`，一列 8 点 |
| `oled` | 数据事务的 STOP 或重复 START | 行文本，另有顶层 `row` 表示从 0 开始的显存页号 |
| `pwm` | 下一个上升沿 | `{"frequencyHz":50.0,"dutyPercent":7.5}` |
| `error` | 已观察到错误的时刻 | 错误说明字符串 |
| `incomplete` | 最终窗口的 `now_ps` | 未完成原因字符串 |

`final=True` 结束本次采集，未完成的采样、事务、命令参数或 PWM 周期才会产生 `incomplete`。它不会撤销先前已确认的事件。错误在可判定时立即报告。参数错误、时间倒退、迟到边沿或累计列缩短抛 `ValueError`。上游须保证通道配置、初值和采集完整，静态或缺失通道没有可用于证明功能通过的事件。

## 协议约定

**UART** 要求 `pin` 和正整数 `baud`，单个位至少 4 ps。`dataBits` 支持 5–9，默认 8。`parity` 支持 `none`（默认）、`even`、`odd`、`mark`、`space`。`stopBits` 支持 1（默认）、1.5、2。空闲高电平后的下降沿触发帧，低位先行，每位中心采样，从起始沿按整数皮秒向下取整。1.5 个停止位还采样末半位的中心。9 位值用 `ord(event['value'])` 取回。坏起始位、未知采样、校验错误和停止位错误均不输出该帧字符。

**I²C** 需要 `scl`、`sda`。`address` 为 7 位地址，`read` 取地址字节最低位，`byte` 保留原始 8 位。每次 START（含重复 START）后地址字节 `index=-1`，数据从 0 起。第九拍低为 `ack=true`。原始总线上的 NACK 记录为 `false`，读事务最后一字节可由主机发 NACK。SCL 上升沿与 SDA 同刻变化、有效采样未知或半字节遇到 STOP 会报错。等待确认一笔设备写入时应同时检查地址、方向、索引和 ACK。

**OLED** 另设 `type="oled"`，按 `address` 过滤写事务，默认 `60`（`0x3c`）。同一总线可另配 `i2c` 观察 ACK。目标写入遇 NACK 会报告 `error`。控制字按 Co、D/C 位切换，支持 SSD1306 页模式 `B0–B7`、低列 `00–0F`、高列 `10–1F`，以及 `20` 寻址模式、`21` 列窗口、`22` 页窗口。已知初始化命令按参数长度跳过。默认 `width=128`、`height=64`，高度为 8 的倍数，最大 64。页式兼容屏可设 `columnOffset`，例如控制器第 2 列对应可见第 0 列时填 `2`。

每个 `pixel` 的第 `i` 位表示 `(x, 8 * page + i)` 的显存位，`i` 从 0 到 7。行事件仅在正常事务边界发布，每个写过的页一次，局部覆盖保留其他列。关节样例的四行对应 `row` 为 0、2、4、6。尚未写入的列没有像素证据。显存坐标不包含翻转、滚动、反显或电源开关效果，实际发光仍需屏幕证据。

默认复用项目 [font.h](../build/stm32f401/joint-servo/src/font.h) 的 5 列字模与 1 列间隔。也可传等宽、单页高、列序的内联 `font`，每个字符对应互异的 0–255 整数数组，内联 `spacing` 默认 0。识别从可见列 0 开始，未知或残缺字模用 `?` 表示，忽略末尾空格。图形内容应以 `pixel` 为准。

```json
{"type":"oled","scl":"C","sda":"D","width":128,"height":32,
 "columnOffset":2,"spacing":1,"font":{"A":[126,17,17,17,126],"-":[8,8,8,8,8]}}
```

**PWM** 需要 `pin`，从上升沿到下一上升沿测周期，从首个上升沿到下降沿测高电平时间。未知电平打断计量。恒高或恒低没有可测周期。每个上升沿也是新周期起点，连续信号在窗口末端通常还有一个 `incomplete`。

## 复核

在仓库根目录运行 `python3 -BS -m unittest discover -s tests -p 'test_run_decode.py'`。测试读取 `build/joint/original1/capture/group-0{0,1}.raw` 与 `build/wave/f401/group-00.raw`，比较单次、累计追加、预载后逐次推进的事件，覆盖校验、停止位、残帧、同刻跳变、NACK、部分改写和越界负例。

- 关节记录中的 343 个 UART 字符、142 个 EEPROM 字节、1,648 个 OLED 总线字节、1,536 列显存和 12 次行写入可与已有 UART、I²C 和显示复判器交叉核对。
- F401 记录中有 `F401 NATIVE HSI16\r\n`、16 个 19.999 ms 周期和一个未闭合周期。`120211888210 ps` 的 `0x78` 地址字节得到 NACK。
