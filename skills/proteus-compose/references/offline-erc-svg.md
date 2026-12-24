# 离线电气检查与 SVG 原理图 · 开源参考

**首版已实现。** [操作说明](../examples/e1_key/README.md#offline)和[双平台验收记录](../build/offline/README.md)对应[目标](../GOAL.md#offline)与[分项任务](../TODO.md#offline)。下列开源项目用于研究算法和设计反例，离线命令没有引入这些项目的代码、符号库或运行依赖。

| 如果最想解决的问题是… | 建议先看 | 预计能省掉的操作 |
| --- | --- | --- |
| 改完接线或阻值，有没有遗漏风险 | [四键八灯算例](#example)和 [ERC 项目](#erc) | 为排查常见接线错误、核对负载而反复开工程 |
| 位号重叠、导线难辨、整页导出裁切 | [SVG 项目与缺陷案例](#svg) | 为看排版、调整标签和生成报告插图而反复导图 |
| 修改 R1 能否保存、重开，K4 是否实际触发 | [现有复验记录](../build/README.md) | 两个提案都不验证这些行为，仍需实测 |

<a id="example"></a>
## 1. 从四键八灯看离线 ERC 的价值

[Windows 复验报告](../build/verification/5d92596e5cd44ab89c0bdbcbb7ed2641/verify.report.json#L73)记录原生 ERC 零错误，SDF 匹配 28 个器件、46 个归一化网络。以下两种场景已加入[离线验收](../tests/test_erc.py)。

**单端网如何判。** [报告中的 22 个单端网](../build/verification/5d92596e5cd44ab89c0bdbcbb7ed2641/verify.report.json#L141)落在 ALE、PSEN、P0.0–7、P1.4–7、P2.0–7。按用途区分闲置输出、未使用的双向口和需要驱动的输入。若 K1 对应的 P1.0 也变成单端网，就要指出它与按键模块声明冲突。直接把所有单端网报错会淹没这条诊断。

**八灯同时点亮时的电流需求。** [原生 SDF](../build/verification/5d92596e5cd44ab89c0bdbcbb7ed2641/e1_key.SDF#L21)写明绿灯 `VF=2.2V`、`IMAX=10mA`、`RS=3`，R1–R8 接 [5 V 电源](../build/verification/5d92596e5cd44ab89c0bdbcbb7ed2641/e1_key.SDF#L205)。[固件 K4 分支](../examples/e1_key/firmware/e1_key.c#L38)会交替写入 `0x00` 和 `0xFF`，所以要评估八灯同亮的工况。按键触发尚未实测。

按 `I ≈ (5 V − 2.2 V) / R` 粗估每支路需求，组电流按未舍入值求和。忽略输出低电平压降、LED 串联内阻及器件离散性。以下是筛查风险的计算值，实测电流仍未知。

| 每支路电阻 | 单灯需求 | 八灯对 P3 的总需求 | 应提示的风险 |
| --- | ---: | ---: | --- |
| 220 Ω | 12.7 mA | 101.8 mA | 单灯、单脚、P3 组及全部输出的估算值均超过相应限值 |
| 330 Ω | 8.5 mA | 67.9 mA | 单灯和单脚估算值下降，八灯同亮仍超过 P3 整组限值 |

[AT89C51 手册第 10 页注 1](https://ww1.microchip.com/downloads/en/DeviceDoc/doc0265.pdf#page=10)给出稳态灌电流限制，单脚 10 mA，P0 合计 26 mA，P1、P2、P3 各 15 mA，全部输出合计 71 mA。LED 的 10 mA 来自本例模型。两者应分别引用。全芯片检查还应计入其他同时工作的输出，不能凭一组估算值宣布整机通过。硬件设计仍需核对工作点、驱动方式和实际器件规格。

<a id="erc"></a>
## 2. 离线 ERC 可借鉴的项目

| 项目与源码入口 | 借鉴点 | 在本项目怎么用 |
| --- | --- | --- |
| KiCad 9.0.9 · [引脚配对矩阵](https://github.com/KiCad/kicad-source-mirror/blob/9.0.9/eeschema/erc/erc_settings.cpp#L43-L58) · [豁免记录](https://github.com/KiCad/kicad-source-mirror/blob/9.0.9/eeschema/erc/erc_settings.cpp#L159-L190) | 12 类引脚按组合区分正常、警告和错误，豁免附理由 | 先筛推挽输出冲突，再看整网驱动。两个双向脚同网时结合实际使用方式判断 |
| SKiDL 3.1.0 · [Python ERC](https://github.com/devbisme/skidl/blob/3.1.0/src/skidl/erc.py#L94-L141) | 去重后检查冲突与网络驱动等级 | 每网诊断一次。逻辑驱动等级和以 mA 表示的负载分别计算 |
| LibrePCB 2.1.1 · [单端网检查](https://github.com/LibrePCB/LibrePCB/blob/2.1.1/libs/librepcb/core/project/erc/electricalrulecheck.cpp#L95-L115) · [命令行测试](https://github.com/LibrePCB/LibrePCB/blob/2.1.1/tests/cli/open_project/test_run_erc.py#L36-L51) | 排除纯图形对象，按真实引脚计数，区分已审批问题 | 保留未接脚清单，并测试带理由的豁免及其失效条件 |
| tscircuit · [自定义电路检查](https://docs.tscircuit.com/elements/drccheck) · [引脚定义不足](https://github.com/tscircuit/checks/blob/22e0d2fa14eeeb699c358353a06ea698c037a0a1/lib/check-all-pins-in-component-are-underspecified.ts) | 查询连通、上下拉、两点间电阻，返回问题器件与端口标识 | 对 LED 检查完整串联路径及旁路。区分管脚支持的功能与电路实际采用的功能 |
| 伯克利 PolymorphicBlocks · [数字负载](https://github.com/BerkeleyHCI/PolymorphicBlocks/blob/a1d89463bd17a4c0bd1375ac034859d002b5b8f1/edg/electronics_interfaces/DigitalPorts.py#L95-L105) · [LED 约束](https://github.com/BerkeleyHCI/PolymorphicBlocks/blob/a1d89463bd17a4c0bd1375ac034859d002b5b8f1/edg/abstract_parts/Led.py#L143-L184) | 汇总负载，与驱动范围比较，建模灌电流型指示灯 | 从单支路扩大到多个 IO 同时工作的端口预算。P3 组限制需另取芯片资料 |

**落地约束。** [扫描器](../vendor/proteus-auto/core/lib_scanner.py#L54-L63)只有八类引脚，`POWER` 没有输入输出之分。按器件资料补充语义，缺失时保留未知。按 [AT89C51 手册第 3 页](https://ww1.microchip.com/downloads/en/DeviceDoc/doc0265.pdf#page=3)区分普通 GPIO 模式下的 P0 开漏和 P1–P3 内部上拉。P0 需要输出高电平与 P0 仅灌电流两种用途要分开判。

<a id="svg"></a>
## 3. SVG 渲染可借鉴的项目

| 项目与源码入口 | 借鉴点 | 在本项目怎么用 |
| --- | --- | --- |
| tscircuit · [符号结构](https://github.com/tscircuit/schematic-symbols/blob/964517cd52d0345f83ae27b111aa58aef052a995/README.md#L55-L69) · [走线与网络标签](https://github.com/tscircuit/schematic-trace-solver/blob/f25d2ccf80273aa05d852db8e4d076ed1eb63237/README.md) | 把图元、尺寸、引脚锚点、别名和文字放进同一符号定义 | 按实际端点约束符号，拥挤时沿导线找标签位置 |
| tscircuit/circuit-to-svg · [跨线与结点](https://github.com/tscircuit/circuit-to-svg/blob/87836efce352093fbec9e2dd87e5798bfdb70e73/lib/sch/svg-object-fns/create-svg-objects-from-sch-trace.ts#L86-L167) · [端口错误标注](https://github.com/tscircuit/circuit-to-svg/blob/87836efce352093fbec9e2dd87e5798bfdb70e73/lib/sch/svg-object-fns/create-svg-objects-from-source-port-error.ts#L26-L104) · [SVG 样例](https://github.com/tscircuit/circuit-to-svg/tree/87836efce352093fbec9e2dd87e5798bfdb70e73/tests/sch/__snapshots__) | 导线、跨线弧、结点与错误标记分层 | 将电气诊断准确标到引脚，允许单独关闭标注 |
| KiCad 10 · [属性文字排布](https://github.com/KiCad/kicad-source-mirror/blob/58c78f867f5aaa22d2240190373726c31b9df030/eeschema/autoplace_fields.cpp#L26-L43) · [跨线显示](https://docs.kicad.org/10.0/en/eeschema/eeschema.html#wire-hop-overs) | 测文字边界，选择候选边，优先避开有引脚的一侧 | 标签检查相邻器件、其他文字和导线。跨线弧只影响外观 |
| KiCanvas · [符号绘制](https://github.com/theacodes/kicanvas/blob/b031159eb74aaa7eef2b026fd85d35bc05ff2095/src/viewers/schematic/painters/symbol.ts#L89-L141) | 实例变换贯穿符号绘制 | 图形、引脚、属性使用同一旋转镜像变换，文字保持可读 |
| Schemdraw · [SVG 后端](https://schemdraw.readthedocs.io/en/stable/usage/backends.html#svg-backend) · [锚点放置](https://schemdraw.readthedocs.io/en/stable/usage/placement.html) | Python 直接生成 SVG，可选文本或路径 | 位号和阻值保留为可搜文字。沿用本项目布局，不依赖绘图游标决定布线 |
| netlistsvg · [SVG 符号与端口](https://github.com/nturley/netlistsvg/blob/d3518f1b5c996a876b72a1a984bb39d3572c47dc/README.md#skin-file) | 符号外观与端口定义分开 | 借鉴符号定义。其 Yosys 输入和 ELK 布局适合另一类网表，已布线工程保留原坐标 |

**建议直接加入回归的三个真问题**

- [#1008 已合并](https://github.com/tscircuit/circuit-to-svg/pull/1008)涉及相邻标签重叠。检查每个标签与周围所有已占区域的关系。
- [#1030 已合并](https://github.com/tscircuit/circuit-to-svg/pull/1030)涉及文字背景遮线与成组引脚号。检查导线能否一直追到符号端口。
- [#1027 已关闭、未合并](https://github.com/tscircuit/circuit-to-svg/pull/1027)描述分支间误连斜线、零长度弧产生 `NaN`。只采用问题场景作为反例，避免把提案当作上游已发布修复。

## 4. 与现有工程如何衔接

| 现有数据 | 首版实现与限制 |
| --- | --- |
| [清单展开与来源](../proteus_compose/circuit.py#L42)已有端点冲突检查。[连接集合](../vendor/proteus-auto/core/schematic.py#L187)会省略普通单端网 | 电气快照从完整引脚表和网络生成。参考 [SDF 比对器](../vendor/proteus-auto/core/sdf_verifier.py#L153-L196)区分激励源驱动的单脚网络和闲置脚。保留原始供电名及别名依据，防止多电源设计被误合并 |
| [CLI](../proteus_compose/cli.py#L60-L69)在[布线前](../proteus_compose/pipeline.py#L96-L131)取得 `.resolved.json` 的数据 | 沿用其展开记录。布线后另取[端点坐标](../vendor/proteus-auto/core/models.py#L63)与[折线、结点](../vendor/proteus-auto/core/models.py#L102)，保证场景对应最终原理图 |
| [目前的预览](../vendor/proteus-auto/core/preview.py#L93-L119)以简化形状为主。[库扫描器](../vendor/proteus-auto/core/lib_scanner.py#L243-L310)只保留部分图元几何 | 首版用自绘标准符号对齐真实端点。后续若要贴近 Proteus 外观，再评估本机图元读取、缺失数据和分发许可。静态数码管图形不代表仿真读数 |

**实现入口。** [快照](../proteus_compose/snapshots.py)复用原布局布线。电气检查分为[接线规则](../proteus_compose/erc.py)和[负载估算](../proteus_compose/erc_loads.py)，图纸分为[符号与文字](../proteus_compose/svg.py)和[走线与几何](../proteus_compose/svg_geometry.py)。供电别名和负载参数限于当前单电源样例。端点用同一标识关联诊断与图纸，隐藏端点无法落图时记入 `unplacedIssues`。

后续若复用代码、符号或字体，按具体版本、文件及资源分别核对许可和署名要求。开源项目的代码许可不自动覆盖第三方器件库。
