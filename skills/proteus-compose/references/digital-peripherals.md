# 用数字信号验收常用外设

适用于 [v2 电路与场景](manifest-v2.md)。先用 `modules` 或 `components`、`nets` 接好电路，再在清单 `peripherals` 中命名观察点。`simulate` 运行 HEX，按场景施加输入，从实际波形判定。外设声明本身不会增加器件或自动接线。见[可运行的三个示例](../examples/digital/README.md)。

## 选信号

`id` 在清单中唯一，以英文字母开头，其余可用字母、数字、下划线或连字符。引脚可写成 `U1.P2.3`、`U1.24`、`K1.1` 或 `net:drive`。每个端点必须唯一映射到 MCU 的一个 GPIO。电阻两端属于不同网络，测量段选时指定 MCU 侧端点。输入与输出绑定会检查脚号别名、重复占用和已有模块极性。同一脚可挂一个 `pwm` 与一个 `buzzer` 观察点。

下表中的 `active`、`segmentActive`、`digitActive` 取 `high` 或 `low`。每条断言还需 `peripheral`、`fromMs` 和 `untilMs`。

| 清单 `type` | 绑定字段 | 场景 `expect` 中的预期 |
| --- | --- | --- |
| `button` | `pin`、`active` | `state` 取 `pressed` 或 `released` |
| `led` | `pin`、`active` | `state` 取 `on` 或 `off` |
| `matrix_keypad` | `rows`、`columns`、二维 `keys` | `pressedKeys` 为窗口内预期的键名数组，空数组表示全部释放 |
| `seven_segment` | `segments`、`segmentActive`，扫描时加 `digits`、`digitActive` | `display` 字符串，动态显示可加 `minRefreshHz` |
| `pwm` | `pin`、`active` | `frequencyHz`、`hzTolerance`、`dutyPercent`、`dutyTolerance` |
| `buzzer` | `pin`、`active`、`mode` | `active` 模式检查 `state` 为 `on` 或 `off`。`passive` 模式检查频率及其容差，可附占空比和容差，也可单独检查 `off` |

## 从按键到输出

[输出示例](../examples/digital/outputs/manifest.json)用 `trigger` 指定 K1，`indicator` 指定低有效 LED，`drive` 指定 PWM。下面是一份可与它一起使用的精简场景。完整的[测试](../examples/digital/outputs/test.json)还检查启动、松开和两种蜂鸣器驱动。

```json
{
  "schemaVersion": 2,
  "name": "按下后点灯并输出脉冲",
  "durationMs": 50,
  "actions": [
    {"atMs":5,"peripheral":"trigger","state":"pressed"},
    {"atMs":35,"peripheral":"trigger","state":"released"}
  ],
  "expect": [
    {"peripheral":"indicator","fromMs":6,"untilMs":34,"state":"on"},
    {"peripheral":"drive","fromMs":6,"untilMs":34,"frequencyHz":1000,"hzTolerance":40,"dutyPercent":25,"dutyTolerance":2}
  ]
}
```

动作和窗口用整数毫秒，实测值与首个偏差用微秒。窗口包含起点，不含终点。按键和 LED 的状态须在整个窗口成立，哪怕中途只错 1 µs 也会记录。脉冲断言检查每个完整周期，至少需要两个合格周期。`dutyTolerance` 的单位是百分点，上例允许 23% 至 27%。有明确错误时记录首次偏差，缺必要采样时保留 `untested`。

## 矩阵键盘

参考[矩阵接线](../examples/digital/matrix/manifest.json)与[测试](../examples/digital/matrix/test.json)。`keys[i][j]` 对应 `rows[i]` 和 `columns[j]`，键名须唯一。动作如 `{"atMs":5,"peripheral":"pad","key":"5","state":"pressed"}`，释放时写 `released`。同一时刻可操作不同键。断言先检查 `pressedKeys`，再给固件留出扫描和显示更新时间，用 `display` 核对结果。

- 当前支持一组低有效行扫描矩阵，每组行或列各 1–8 条线。所有行须在一个端口，所有列也须在一个端口。行列可以共用一个端口的不同位。列端口不得叠加额外的外部驱动。
- 固件须释放列锁存并逐行拉低。引擎在行输出改变后按闭合键更新列驱动。复判同时查看端口、`matrix.external` 和 `matrix.latch`，在单行稳定 1 µs 后取样。按键保持时间和断言窗口应足够覆盖整轮扫描。未扫描到某行且无明确偏差时标记待验。
- 同键重复、同刻冲突、可能形成鬼键的三角组合会在场景校验时报错。模型不模拟二极管、防抖电路、电阻网络或接触电阻。

## 数码管与测量边界

段线按 `a b c d e f g` 顺序填写，可在末尾加 `dp`。静态单字省略位选。动态扫描用 `digits` 从左到右指定 1–8 个位选脚。预期字符取 `0–9`、`A–F` 或空格，后缀 `.` 点亮前一位的小数点。`"1.2"` 占两位。多位同时使能将报告重叠。检查刷新率时，每位都需重复出现，按最慢的实测间隔判定。见[共阴双位示例](../examples/digital/display/manifest.json)。

当前后端沿用 AT89C51、12 MHz、12T 和 [4 KiB 程序范围](../build/f2/README.md)。`--electrical` 可核对采集时的清单和接线。`checks.offlineFunction` 只说明数字驱动满足预期。实物亮度、供电余量、蜂鸣器实际发声和 Proteus 界面操作另行验收。字段定义见[清单 Schema](../schemas/manifest.v2.schema.json)和[场景 Schema](../schemas/scenario.v2.schema.json)。
