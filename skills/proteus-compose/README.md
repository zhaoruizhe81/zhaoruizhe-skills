# Proteus Compose 执行包

[任务入口](SKILL.md) · [器件配置](profiles/) · [JSON Schema](schemas/) · [来源和版本](manifest.json) · [引擎许可](vendor/proteus-auto/LICENSE)

Python 3.10 以上，无需安装本项目。进入解压目录执行下列命令，或把脚本和输入换成绝对路径。将输出写在包外，重复执行换新目录。

```sh
python -BS prq.py --help
python -BS prq.py validate samples/e1_key/manifest.json --syntax-only
python -BS prq.py check samples/e1_key/e1_key.electrical.json --manifest samples/e1_key/manifest.json -o ../out/key.erc.json
python -BS prq.py inspect samples/counter/counter.pdsprj
python -BS prq.py extract samples/counter/counter.pdsprj -o ../out/net.json
python -BS prq.py render samples/counter/counter.scene.json --manifest samples/counter/manifest.json -o ../out/counter.svg
python -BS prq.py instrument inject samples/counter/counter.pdsprj --plan samples/counter/counter.inject.json --sdf samples/counter/counter.SDF -o ../out/wired
python -BS prq.py wave samples/counter/counter.pdsprj --plan samples/counter/counter.json --replay samples/counter/raw -o ../out/wave
```

计数器的时钟为 2 Hz。`raw/` 收录带探头的测量副本和原始记录，`counter.SDF` 是另一次仪表接入的网表。纯逻辑计数器的电气规则覆盖有限，`check` 退出 3。四键八灯的同版快照可检查负载，退出 0 仍有 18 条告警。

## 执行环境

| 任务 | 需要的环境 |
| --- | --- |
| 8051 固件 | `python prq.py simulate samples/e1_key/manifest.json --scenario samples/e1_key/scenarios/k2.json --sim /path/to/ucsim_51 -o ../out/k2`，实测 uCsim 0.9.12。重放时把 `--sim` 和路径换为 `--replay ../out/k2` 并给新输出目录 |
| STM32 离线执行 | Python 包 `unicorn==2.1.4`，另备目标清单、场景和固件。装有依赖时去掉 `-S` |
| 生成和原生运行 | 先设置 `PROTEUS_HOME`，例如 PowerShell 的 `$env:PROTEUS_HOME='E:\Tools\Proteus\8.17'`。需要真库、工程模板和 Pillow。桌面操作还需 Windows 交互会话、pywin32、NumPy，部分旧读数需 Windows OCR |
| `wave` 和 `run` | 已验证 32 位 Proteus 8.17，Python 可为 64 位。仅实采使用包内固定摘要的模型。`wave` 时间为仿真皮秒，`run` 的等待按仿真时间，桌面操作另有限时 |

```powershell
python prq.py search AT89C51
python prq.py device AT89C51
python prq.py validate samples/e1_key/manifest.json
python prq.py compose samples/e1_key/manifest.json -o ../out/key.pdsprj
python prq.py verify ../out/key.pdsprj --manifest samples/e1_key/manifest.json
```

## 版本与扩展

引擎许可仅覆盖随附的 `vendor/proteus-auto`。本项目的代码、示例、实测数据和自建模型保留各自来源，不额外授予许可。Proteus、器件库、VSM SDK 和外部后端由运行环境提供。包内 [模型源码](proteus_compose/resources/vsm/) 适用 VSM API 110、1 ps。若需开发模型，在配置好的 MSVC x86 环境中使用 `cl /nologo /EHsc /O2 /MT /LD /I"C:\VSM\sdk" prq_wave.cpp /link /OUT:PRQ_WAVE.DLL`。另一模型将 `wave` 和 `WAVE` 换为 `run` 和 `RUN`。在单独目录编译，替换前须重做模型验证并更新固定摘要。

历史案例可按[固定版本索引](CASES.md)单独使用。工具参数见 `python prq.py <命令> --help`。完整语法示例可参考[已发布的工具说明](https://github.com/zhaoruizhe81/zhaoruizhe-skills/blob/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose/references/execution-tools.md)，其中 `build/`、`examples/` 目录属于完整版。
