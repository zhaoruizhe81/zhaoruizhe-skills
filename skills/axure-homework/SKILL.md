---
name: axure-homework
description: 生成、修改和排查 Axure RP9、RP11 原型及其说明文档。用于 .rp 文件、RP/1、商城与购物车交互、中继器、元件绘制、版本兼容、打开崩溃、Report Error、发布失败、悬空引用、圆角和金额联动问题。默认新建 RP9，修改既有工程时保留原件和原格式。
---

# Axure 原型制作与修复

在本技能根目录运行命令。环境、可执行示例和全部 CLI 参数见 [README.md](README.md)。使用随附的 `scripts/zee-rp/` 和根目录依赖。首次安装执行 `npm ci`，为 Python 环境安装 `scripts/zee-rp/requirements.txt` 中的依赖。

## 选择工作方式

| 用户要做什么 | 操作 |
|---|---|
| 从零生成可编辑源文件 | 写 RP/1，生成独立新文件。默认 `target: 9`，明确需要 11 时用 `target: 11` |
| 在已有工程上增删改页面 | 只在副本中使用 Axure 原生 Duplicate、重命名、画布复制和交互编辑。禁止向已有工程注入生成页 |
| 文件打不开、某页报错、发布中断 | 先审计原件，再对副本做单变量排查和有证据的修复，见下文“修复已有工程” |
| 文件需要兼容旧版本 | 核对文件头和目标软件。优先从原始 spec 重新生成目标版本，保留现有工程。改文件名、改文件头、剥离未知字段都不能保证降级可用 |

RP9 文件头为 `ac ef 09 00`，RP11 为 `ac ef 0b 00`。RP11 打开 RP9 可能要求升级，另存后要再次核验版本。面向 RP9 交付时，验收也必须用 RP9。

## 生成新工程

1. 运行 `npm run doctor` 或 `npm run doctor -- 11`。模板须在目标版本中新建、保存并重新打开。保留名为 `Page 1` 的唯一空白页。仅需要复制已验证模板时用 `make_blank.mjs`。不要用裁剪客户文件、改名后的示例或跨版本资源制作模板。
2. 从 `scripts/zee-rp/examples/rp-language/booking.json` 了解组件、列表、面板、变量、校验和复位的组合方式。按本次内容设计页面与交互。运行 `node scripts/check_ui_quality.mjs /abs/spec.json`，逐条处理错误并核实警告。
3. 取全新输出目录。在 `args.json` 写入 `{"source":"/abs/spec.json","output":"/abs/out.rp"}`。调用 `node scripts/mcp_call.mjs generate_prototype /abs/args.json --result /abs/result.json`。缺省版本为 9，RP9 面板名默认 `*`。优先检查遗留的 `AXURE_BLANK_TEMPLATE` 是否覆盖了版本模板。
4. 核实退出码、当次结果 `status=completed`、`output` 和预览。再执行 `node scripts/audit_rp.mjs /abs/out.rp --json` 及 `node scripts/check_ui_quality.mjs /abs/spec.json --rp /abs/out.rp`。比较页名、数量、面板状态和关键交互。完成文末实机验收。

### RP/1 编写要点

- 顶层使用 `language: "rp/1"`、`target`、`name`、`pages`。页面有唯一 `id`、`name`、`canvas` 和 `root`。跨页导航引用页面 `id`。区分页面、组件实例和面板状态的作用域。
- 在绝对定位的 `stack` 中核对生成后的坐标，避免重复加入父偏移。背景和文字用父子关系。需要内边距的文字外包 `box`。遇到 `no_missing_glyphs` 先检查实际字体和字符覆盖。
- 变量在顶层声明。数值显示用 `{"fn":"text","args":[...]}`。条件分支写非空 `actions`。更新后同步检查所有依赖的文字、面板、显隐和跳转目标。
- 中继器优先直接绑定 `{"item":"字段"}`。复杂显示文本在数据层预先算好。遇到加载阶段崩溃，先用最小中继器和少量记录复现，再分别加入数据动作、面板动作和行内表达式。检查新增行的 ID 是否唯一。
- 复位用例要同时验证输入、状态文案、选中项、全局变量和面板。成功页返回表单后重新提交一遍。

### 视觉和交互质量

- 用 `node scripts/verify_interactions.mjs spec.json scenario.json` 检查交互。场景独立写操作、预期和每步不变量，参考 `examples/verification/` 的订单与预约。静态界面检查默认兼容原有商城提示，其他业务可选 `--profile generic`。不要把具体业务的变量名、金额或文案写入通用运行器。
- 图片和图标用真实素材。缺图时可用 `python3 scripts/make_icons.py /abs/icons` 生成透明 PNG。检查选中、未选中、禁用三种状态。非本地图片需另查发布后的可用性。
- 遮罩后保留真实页面。半透明效果有差异时，使用透明 PNG 叠在场景和弹层之间。检查模态关闭与遮罩下的误触。
- 圆角检查会读取 `VectorShape.MyStyle`、半径 `3221225543`、几何模式 `3221225552` 和曲线手柄。旧样本存在半径为正、实际渲染为直角的情况。必须在目标版本画布和本地发布页对照检查。
- 数量控件成对提供加减动作，操作同一份数量，减到零后继续点击也要保持零。减法分支应校验当前数量足够本次扣减。中继器的动作和条件要落在同一行。
- 购物车、结算、支付和结果页从同一份数量与单价计算应付额。明确配送费、优惠门槛和舍入规则。手算空车、单件、多件、门槛上下及退回修改后的金额。静态检查只覆盖常见结构。

## 修复已有工程

原件只读。工作副本、实验副本和交付副本分别命名。先记下原文件版本、页名、元件数、故障页面和重现步骤。每轮只改变一个因素，保留前后审计报告。

```sh
node scripts/audit_rp.mjs /abs/work.rp --json
```

| 证据 | 下一步 |
|---|---|
| `parseErrors`、`coverageIssues` | 停止二进制修改。检查文件截断、记录缺失、解析器版本和备份 |
| `danglingObjref` | 按记录内 ID 查询所属对象和字段，核实图层、对象表与共享依赖 |
| `danglingExtref` | 沿 `sources` 查交互和 GUID 表。只在确认业务目标后用 `fix_paths3.mjs` 的显式映射，或在 GUI 重建交互 |
| `crossRecordRefs` | 已经解析到其他记录的实际元件。保留合法的跨页、面板和中继器引用 |
| `synthPages` | RP9 元件含 `Error` 特征。结合来源、逐页复现和对照副本判断，确需排查时只移除布尔假值 |
| `styleIssues`、`orphanPaths` 或 RP11 原生 `errorFields` | 结合界面症状核实。不要只凭提示批量删字段 |

`.rp` 是二进制容器。tag 3 表示记录内对象编号，tag `0x16` 通过源记录的 GUID 表解析。`OwnerId`、`diagram-id` 和交互目标有不同语义。禁止用首个控件代替未知引用。开发修复脚本时先收集反向引用，多条记录通过 `replaceRecords` 一次提交，走 `transformFile` 保护原件和输出。

若具体页面可重复触发异常，分别在独立副本隔离页面级 `interactionmap`、控件 `InteractionMap`、动态面板、文本框或图片。`strip_dp.mjs` 等脚本会删内容及相关动作，定位后从保留内容的副本重建。遇到未知入边或重名页先核实对象归属。Duplicate 可能继续携带旧控件的损坏交互，复制后复查。保存升级不会自动修好引用。

## 图标和说明文档

- 要求原生元件绘制时，检查对象类型确为 `VectorShape`。`make_fy_icons.mjs` 适用含九个目标矢量的指定页面。控制点坐标归一化，Y 轴向下，手柄为绝对坐标。圆用四段贝塞尔，控制距离约 `0.5523r`，孔洞与外轮廓反向绕行。检查填充、孔洞和旋转。
- `make_fy_specs.py` 是商城、购物车、官网与后台的专用变体脚本。每次核对名称、价格、优惠和表达式的一致性。
- `make_diagrams.py` 可生成流程、架构、线框图，并处理 `mall_home.png`、`mall_login.png`、`mall_detail.png`、`mall_cart.png`、`mall_mine.png`。已裁剪的图使用 `--no-crop`。`generate_fy_doc.js` 接收配图目录、输出文档、`--name` 与 `--class`。先核实正文与当前项目相符，再检查实际分页、图像比例和按钮边界。

## 实机验收与交付

1. 打开本次副本，确认文件名、页树与画布。逐页打开发生过故障、改过交互、包含面板和重建过的页面，抽查未改动页面。检查圆角、字体、图片、图层和弹窗。
2. 操作前核实前台文档与对话框。未确认归属的恢复、保存、升级提示保留给用户。系统抢走焦点时暂停点击。页面树可尝试单击后回车。中文搜索可用剪贴板粘贴并确认过滤结果。
3. 在 macOS 上优先用 `node scripts/axure_open.mjs /abs/work.rp --publish-local` 在独立实例发布。遇到旧实例的恢复提示保留原样。检查返回的 `status`、`publication.ok` 和逐页清单。自动确认受阻时用 `axure_publish.mjs watch` 配合手动本地发布，或 `verify` 复核本次结果，命令见 README。
4. 用 `node scripts/verify_interactions.mjs spec.json scenario.json --html /abs/html` 重放同一场景，目录取自本次 `output`。核对 `browser` 的实际结果。无 spec 的已有工程在浏览器实测主要流程、失败分支、返回和复位。修复后重新发布并重测失败分支。
5. 交付说明写明文件路径、版本、静态检查结果、实开与发布范围、已验证的交互和未完成项。预览和解析结果都不能替代目标软件验收。
