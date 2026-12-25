# 原理图版面复核

版面复核读取布线完成后导出的 `.scene.json`。底图沿用普通 SVG 的符号、文字与布线，标注图另加功能区、预留区和问题定位。右侧清单可点击定位，悬停图面边框可查看对应说明。清单展示前八处区域和前八项问题，JSON 保留全部记录。

## 判定与证据

| 报告项 | 判定依据 |
| --- | --- |
| `verified` · `wire-body` | 导线中心线有一段进入其他非终端器件快照包围盒的严格内部。沿边、仅触角以及线路自己的端点器件均排除。记录位号、网络、折线索引和侵入段。 |
| `suggestions` · `text-overlap` | 根据 SVG 最终文字位置、字号、方向和估算字宽检查文字、器件包围盒、可见引脚、导线和连接点。器件内部引脚名允许占用自身包围盒。估算字框与实际字形可能有差异。 |
| `suggestions` · `region-outside`、`region-intrusion` | 器件包围盒越过配置区域，或两个区域交叠且交叠处有非终端器件。 |
| `suggestions` · `instrument-clearance` | 预留区与器件、可见引脚、折线、连接点或估算字框相交。报告逐项保留占用类型和相交坐标。 |
| `suggestions` · `orientation` | 快照角度或指定引脚的实际朝向与配置不一致。引脚朝向取世界坐标的根部到端点，能反映镜像后的方向。 |

报告坐标沿用 SVG 用户坐标，向右、向下为正，每格 20 单位。`sceneDigest`、`designId` 和 `configDigest` 用于追溯输入。`render` 保留底图的未知符号及几何告警。快照包围盒能证实位置关系，原生图元轮廓、系统字体和跨线弧的实际像素需在对应画面核对。

## 独立配置

配置文件需要 `schemaVersion: 1`。`regions`、`instrumentKeepouts` 和 `orientations` 均可省略。每组条目使用唯一 `id`。区域可加 `label`，默认显示 ID。坐标框写作 `[xmin, ymin, xmax, ymax]`，单位为快照网格，Y 向上。

| 字段 | 配置方式 |
| --- | --- |
| `inferRegions` | 默认 `true`。未显式归区的器件按快照 `module` 聚合，每个自动分区至少包含两个非终端器件。 |
| `regions` | 用 `modules` 和 `refs` 选中属于该区的器件，可以同时使用。每个位号只归入一个区。可用 `box` 指定边界，省略时包住成员的器件、可见引脚和文字。 |
| `instrumentKeepouts` | `box` 指定一块预留空间。`allowRefs` 允许指定器件及其引脚、文字占用，`allowNets` 允许指定快照网络的导线和连接点占用。两者使用快照中的精确位号或网络 ID。 |
| `orientations` | 用 `refs` 和 `devices` 选择适用器件。偏好可用 `rotation` 指定 `0`、`90`、`180` 或 `270`，也可用 `pin` 和 `direction`（`left`、`right`、`up`、`down`）检查可见引脚朝向。 |

对于快照没有分组的独立器件，用 `refs` 把它们归到同一个功能区。测量仪器预留区只标记供后续放置用的空白范围。

## 四键八灯样例

[示例配置](../examples/layout/e1-key-330.config.json)将四键八灯分为按键输入、主控与晶振、LED 输出三区。330 Ω [标注预览](../examples/layout/e1-key-330.marked.png)呈现蓝色的示波器留白和琥珀色的逻辑分析仪占用位置。后者包含 5 段线形占用。LED1 的 A 脚朝上，与配置的朝左偏好不同。[复核明细](../examples/layout/e1-key-330.report.json)记录了 0 项已证实问题和 2 项建议。

复跑 220 Ω 快照得到相同的分区和建议。仓库留存的 [220 Ω Proteus 原生帧](../build/control/verification/864f6907eba94bae9df95395a558698c/frame-0.png)可对照按键在左上、主控在中央偏下、LED 在右及预留位置的走线。原生帧中的 LED 位号更靠近走线，文字复核以离线 SVG 的排版为准。330 Ω 版的[既有原生记录](../build/offline/README.md)保留了 SDF 和 ERC，对应的是电气复核。本次图面核对使用仓库留存资料。

`python -B -S -m unittest discover -s tests -p 'test_layout_review.py' -v` 覆盖临界接触、穿线、文字估算、仪表占用豁免、配置校验，以及 CLI 的三个退出码。`python -B -S -m unittest discover -s tests -p 'test_svg.py' -v` 核对原有 SVG 行为。
