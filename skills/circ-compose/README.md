# circ-compose

用 `circq` 生成、修改和验证可编辑的 Logisim-evolution 电路。Agent 根据题目查询元件、连接端口、定义子电路，再用独立计算的预期值检查实际输出。已有 `.circ` 可以直接检查、仿真和追踪故障。

## 跑通第一个电路

将整个 `circ-compose/` 目录复制到客户端的技能目录。直接使用命令行时，在本目录运行以下命令。Python 3.10+ 可独立校验清单。生成、仿真与出图还需 JDK 21+、Logisim-evolution 3.9.0 和 logisim-toolkit，见[安装与版本校验](references/setup.md)。

```sh
export S="$PWD"
python3 -B scripts/circq validate examples/xor.json
python3 -B scripts/circq doctor
out=$(mktemp -d)
python3 -B scripts/circq compose examples/xor.json -o "$out/xor.circ" --png "$out/xor.png"
printf '%s\n' "$out"
```

检查 `doctor` 的 `toolkit_status`、`jar_status` 和 `jdk_status`。固定环境下三项均为 `match`。示例覆盖异或门的四种输入，在输出目录生成可编辑工程和预览图。发布命令会保护已有文件，重跑时请使用新的输出路径。

## 按任务查阅

| 任务 | 入口 |
| --- | --- |
| 设计新电路 | [技能工作流](SKILL.md) · [元件查询](references/catalog.md) · [通用清单](references/generic.md) · [示例](examples/) |
| 验证时序与控制路径 | [仿真与验收](references/checks.md) · [覆盖报告](references/coverage.md) · [RAM 与三态总线](references/memory.md) |
| 定位故障、修改旧工程 | [内部探针与追踪](references/tracing.md) · [接口修改](references/editing.md) · [布局比较](references/layout.md) |
| 复验技能 | `python3 -B -m unittest discover -s tests -v` · [陌生题评测](evals/README.md) |

验收基于 Logisim-evolution 3.9.0 无头加载、回读和仿真。其他版本及 GUI 操作需另验。三态争用检查针对每步信号稳定后的状态。

本技能采用 [MIT 许可](LICENSE)。[Logisim-evolution](https://github.com/logisim-evolution/logisim-evolution) 和 [logisim-toolkit](https://github.com/SalihAwesome/logisim-toolkit) 单独安装，各自遵循上游许可条款。
