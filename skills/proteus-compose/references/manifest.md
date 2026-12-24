# Proteus Compose 清单 v1

既有四键八灯清单可继续使用 v1。声明独立器件、混合接线、纯逻辑电路或按网络名测试时，请用[清单与场景 v2](manifest-v2.md)。

从[四键八灯示例](../examples/e1_key/manifest.json)开始，在仓库根目录执行静态检查。

```sh
python prq.py validate examples/e1_key/manifest.json --syntax-only
```

Python 入口为 `proteus_compose.manifest.load_manifest(path: Path) -> dict`。它读取 UTF-8 JSON（可带 BOM），返回原始字段值，保留模块顺序和固件相对路径。静态检查只用标准库，无需 Proteus、器件库或 HEX 文件。

## 字段与单位

下列字段全部必填，名称区分大小写。每个对象都禁止重复键和额外字段。整数使用 JSON 整数写法，字符串 `"1"`、布尔值 `true`、小数 `1.0` 和指数写法 `1e0` 均不可代替整数。

| 字段 | 约束及含义 |
| --- | --- |
| `schemaVersion` | 整数 `1` |
| `name` | 工程名，遵循下文的单个文件名规则 |
| `mcu.ref`、`mcu.device` | 单片机位号固定为 `U1`，型号固定为 `AT89C51` |
| `mcu.clockHz` | 正整数，单位 Hz。`12000000` 表示 12 MHz，供 MCU 时钟和晶振共用 |
| `mcu.minimalSystem` | 布尔值 `true`，启用晶振、两只 22 pF 电容、复位和 EA 接线 |
| `mcu.firmware` | 相对于清单所在目录的 `.hex` 路径，扩展名大小写不限 |
| `modules` | 数组，至少一组，`keys` 与 `led_bar` 各最多一组，顺序任意 |

每个模块包含以下公共字段，并按类型增加一个电阻字段。

| 字段 | 约束及含义 |
| --- | --- |
| `id` | 全清单唯一的字符串，至少含一个非空白字符，不含控制符或换行符 |
| `type` | 独立按键 `keys` 或 LED 灯组 `led_bar` |
| `target` | 固定为 `U1` |
| `port` | `P0`、`P1`、`P2` 或 `P3` |
| `start`、`count` | 起始位为整数 0–7，数量为正整数，`start + count <= 8` |
| `active` | `low` 表示低电平按下或点亮，`high` 表示高电平按下或点亮 |
| `pullOhm` | 仅 `keys` 使用。正整数，单位 Ω。`low` 配上拉，`high` 配下拉 |
| `resistanceOhm` | 仅 `led_bar` 使用。每只 LED 的串联限流电阻，正整数，单位 Ω |

## 路径和文件名

`firmware/e1_key.hex` 以 `manifest.json` 所在目录为基准。各段用 `/` 分隔，可直接写 `e1_key.hex`。禁止绝对路径、盘符、反斜杠、空段、`.`、`..` 和指向清单目录外的符号链接。

`name` 和固件路径各段允许内部空格，例如 `测试固件/demo board.HEX`。每段须非空，首尾无空白，末尾无句点。禁止控制字符、换行符、`< > : " / \ | ? * { }` 和 Windows 设备保留名。保留名忽略大小写及扩展名，包括 `CON`、`PRN`、`AUX`、`NUL`、`CONIN$`、`CONOUT$`、`COM1`–`COM9` 与 `LPT1`–`LPT9`，也包括设备编号的上标形式 `¹²³`。

静态检查允许路径尚未创建。构建时还需确认 HEX 实际可读、最终路径仍位于清单目录内，并检查写入工程的文件名能否无损编码。`PROGRAM` 只使用与工程放在同一目录的 HEX 文件名。

## IO 归属和报错

一个模块独占从 `start` 到 `start + count - 1` 的全部 IO，禁止跨端口续接。按键占用 `P1.0`–`P1.3` 时，灯组可用 `P1.4`–`P1.7`。灯组若从 `P1.3` 开始，两组就会争用 `U1.P1.3`。同一按键的 IO、开关和上拉电阻属于同一条网络，只计算一次占用。

加载失败抛出 `ValueError`，字段位置用 JSON Pointer 表示，数组从 0 计数。根级解析错误用 `/` 标识。将示例的灯组数量改为 `9` 会指出 `/modules/1/count` 和第一个越界引脚 `P3.8`。重复 ID 或 IO 冲突会指出双方的路径。

## 版本与校验范围

[JSON Schema 2020-12](../schemas/manifest.v1.schema.json) 可供编辑器检查字段、模块类型、数量和位范围。运行加载器还会检查原文中的重复键、整数写法、模块 ID 唯一性、跨模块 IO 冲突和符号链接越界。静态通过只确认清单满足上述约束，器件引脚、实际接线和仿真行为需另行验收。

v1 遇到未知版本或未开放字段（如 `components`、`nets` 和 `at`）直接报错。引入不兼容变更时应升级 `schemaVersion`，保留旧样例或提供迁移说明。
