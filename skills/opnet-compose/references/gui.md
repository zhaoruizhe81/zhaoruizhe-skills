# Modeler 复核

本页仅适用于 L4。常规交付、结构排错、曲线分析和统计复判见[离线工作流](offline.md)。在新模板或新版本首次验收、编辑器兼容性存疑、用户要求实际截图或可编辑性验证时使用本页。

用本次交付 ZIP 的新解压副本复核。保留原包和本地复跑证据。需要登录、确认使用协议或处理许可证时，由使用者完成相应操作。不要关闭、保存或修改其他工程。

## V2 检查步骤

将解压后的工程根目录和依赖的标准模型库加入搜索路径。核对各子网、链路两端、节点模块、统计线、进程与场景。打开副本测试编辑和保存，按 `.seq` 复跑并核实事件和进程输出。记录中 `sha256` 绑定本次 ZIP，`scenarios` 按清单顺序列出场景 `id`。核实后填写 `topology`、`simulation` 为 `true`，附同名 PNG。场景含 `arguments` 时还须核实提升值并提供 `promoted` 和 `promoted.png`。命令只验证记录与文件绑定，画面由操作者核实。

## V1 检查步骤

1. 在 Windows 交互桌面启动 OPNET Modeler 14.5.A，保留标准库搜索路径并加入含六个模型的目录。通过 Modeler 打开 `<project>.project/<project>.prj`，避免系统文件关联打开其他应用。记录任何模型转换或丢失属性提示。
2. 在 Scenarios 中按清单逐一切换，进入 `top.pksw2`。核对一个 hub、N 个终端和 N 条双向链路，执行 Verify Links。把场景名称和完整拓扑拍入 `topology.png`。出现异常的场景单独保留截图。
3. 打开中心节点模型，核对每个 `rcv<i>` 到 hub 输入端口 i、hub 输出端口 i 到 `xmt<i>` 的包流。注意最后一对端口和跨两位数的包流名。保存 `hub.png`。
4. `promoted` 模式需检查终端 `src` 的 `Packet Interarrival Time` 已提升，在每个场景的仿真序列中核对 `*.*.src.Packet Interarrival Time` 与 `constant (秒数)`。在副本中确认可编辑、保存、重新打开并运行，保存 `promoted.png`。若只在 Advanced 手填后可用，单列说明，保留待复核状态。`subnet_user_id` 模式检查各子网整数 `user id`。
5. 打开 DES → Results → Compare Results → DES Graphs。选 Current Project，勾选清单对应的全部场景并叠加曲线。截图需包含图例、坐标轴和统计名称。先检查原包向量，若需重跑，使用另一个副本避免覆盖原结果。

| 图片 | 指标 | 显示方式与核对值 |
| --- | --- | --- |
| `delay_s.png` | Global Statistics → ETE Delay | As Is，核对原始时延样本与时间位置 |
| `up_pct.png` | Object Statistics → pksw2 → node_i <-> hub [0] → point-to-point → utilization --> | time_average，末值与 `up_pct` 比较 |
| `down_pct.png` | 同一链路的 utilization <-- | time_average，末值与 `down_pct` 比较 |

`i` 取清单 `statistics.link_node`。以本次 `verification.json` 与 `results/` 中的 CSV 为准。时延以秒计，利用率以百分数计。留意图例误选、方向反置、所有曲线重叠或单一场景缺失。

## 人工记录

在构建目录外建立复核目录，把原始 PNG 与 `review.json` 放在一起。下面是四终端示例的空白记录。复制本次 `verification.json` 的 `sha256`，场景名按清单顺序列出。每一项经人工核对通过后才填 `true`。自行调度模式省略 `promoted`。

```json
{
  "sha256": "",
  "scenarios": ["low", "high"],
  "topology": false,
  "hub": false,
  "delay_s": false,
  "up_pct": false,
  "down_pct": false,
  "promoted": false
}
```

```sh
./opq verify examples/four.json --out build/quad-01 --require-gui --gui-review review/review.json
```

命令核对包摘要、场景顺序、勾选项、同名 PNG 文件头和最小大小。图中内容由验收人判断。缺记录时单独使用 `--require-gui` 返回 3，提供了错误记录时按校验或文件读取错误返回。截图与记录单独交付，避免改动已复跑 ZIP 的摘要。
