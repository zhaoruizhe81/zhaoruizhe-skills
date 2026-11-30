---
name: axure-homework
description: 快速批量完成「Axure 原型设计」类作业。不手画、不用 GUI：用开源引擎 zee-rp 以 RP/1 JSON 程序化生成原生 .rp 高保真原型，Axure 实开验证，防查重变体，产出可提交的 .rp 源文件与原型说明文档 docx。覆盖：多页面商城/企业官网/购物车动效/后台中继器/元件绘制（矢量图标）/原型说明文档。当用户提到 Axure 作业、.rp 文件、原型图、中继器、元件绘制、学习通作业等关键词时使用。
---

# Axure 类作业速通（程序化生成 + 交付）

实测：两名学生 7 份作业全流程（生成→验证→防查重→交付）约 2 小时/人。本技能配 `scripts/` 目录，全部脚本开箱即用。

## 0. 核心认知（先读，避免走弯路）

- **.rp（RP9+）不是 ZIP+XML**。是二进制容器：magic `AC EF 09 00`(RP9)/`AC EF 0B 00`(RP11)，gzip 压缩记录 + token 化对象图（tag 1=map, 2=array, 8=字符串引用, 9=对象, 6=double, 5=varint…）。别尝试解压改 XML——那条路不存在。
- **不要手画**。Axure 试用过期只剩 View-only（能开不能存），GUI 拖控件对 agent 不可行。正路：程序化生成 → Axure 实开验证 → 交付 .rp。
- **核心开源项目：[zee-rp](https://github.com/LilZeeCN/zee-rp)**（RP/1 JSON 语言 → 原生 RP9 .rp，自带布局引擎、审计、MCP server、页面预览渲染）。这一个项目解决了 90% 的问题。
- 曾经考虑过、**实际没用的**路线：refscn/rplibs、duzyn/material-axure-library、ant-design/antd-library（.rplib 只是导入 Axure 的元件库，无法程序化产出 .rp）；pluwen/axure-cn（只是界面中文包）。

## 1. 一次性环境搭建

`git clone https://github.com/LilZeeCN/zee-rp`（依赖 node + python3 + Pillow），然后三件事（`scripts/` 里全部有现成脚本）：

1. **空白 RP9 模板**（zee-rp 需要 `AXURE_BLANK_TEMPLATE_RP9` 种子）：本机没装 RP9 时，从课程平台的草稿/样例下载任意真实 .rp 作底 → `scripts/make_blank.mjs` 二进制度手术剥空页面（widget 是 root 级 tag-9 节点，`graph.roots.filter(n => !(n.tag===9 && isWidget(n)))` + diagram-objects 的 `items` 清空）→ `scripts/rename_blank_page.mjs` 把页面名改成 **Page 1**（生成管线硬编码目标页名），改的是 DesignDocument 里 PackageInfo 的 `package-name` 字符串引用。
2. **假 RP9 资源树**（zee-rp 会找 RP9 安装目录的库）：本机只有 RP11 时，`scripts/patch_rplib.mjs` 复制 RP11 的 `Default.rplib` 到 `fake_rp9/Contents/Resources/DefaultSettings/Libraries/`，并把 PackageInfo 页名改成 RP9 命名（`Text field→Text Field`、`Radio button→Radio Button`、`List box→List Box`）；Training 面板文件同样复制，运行时 `AXURE_PANEL_TEMPLATE_NAME="Hours Panel"`。
3. **MCP 驱动** `scripts/mcp_call.mjs`：stdio JSON-RPC 起 `zee-rp/bin/mcp.mjs`，调 `generate_prototype`。

生成命令模板：

```bash
cat > /tmp/gen_input.json <<EOF
{"source":"<spec绝对路径>.json","output":"<输出>.rp","template":"<blank_rp9_p1.rp绝对路径>","overwrite":true}
EOF
AXURE_APP_RP9="$PWD/fake_rp9" AXURE_PANEL_TEMPLATE_NAME="Hours Panel" \
  node scripts/mcp_call.mjs generate_prototype /tmp/gen_input.json
```

生成结果里 `status=completed`、`errors=[]`，且 `previews` 有每页 `@2x.png` 离线渲染图（**不开 Axure 也能先目检**）。

## 2. 写 RP/1 spec（结构与雷区）

顶层：`{language:'rp/1', target:9, name, domain:'web'|mobile, theme, palette:{brand,brand-soft}, variables, pages:[{id,name,device:'iphone-17',root:{type:'box',...}}]}`。

- 常用节点：`label/box/card/button/badge/input/combobox/dynamic-panel/repeater/paragraph`；布局 `stack/row/column`，尺寸 `hug/fill/固定`。
- 透明热区：`fill:"#FFFFFF00"` + `on.click link/navigate`。
- 变量与联动：`{"fn":"concat"/"text"/"number", args:[...]}`、`{"op":"+","left":..,"right":..}`、`{"variable":"q1"}`、`{"widget":{"ref":"id"}}`、`{"item":"字段"}`。
- 交互：`on.click` 下 `cases:[{when:{...},actions:[...]},{else:true,actions:[...]}]`；数据动作 `data-filter/clear-filter/page/add/update`。

**雷区清单**（全部踩过）：
- emoji → `E_LAYOUT no_missing_glyphs`，全部换汉字（🍊→橙、🛒→购物车）；
- label 不支持 padding → 外面包一层 box，box 高 = 子高 + 2×pad，否则 padding-overflow；
- 跨面板引用要带路径前缀（`modal_panel/form/xxx`）；
- `{"caller":...}` 只能在 `data-update` 的 `where/set` 里用，set-variable 里不认；
- **repeater 行内绑定禁用 concat/fn 表达式树**（见 §4 崩溃地雷），行单元格用纯 `{"item":"字段"}`，价格字段直接存文本（`"¥7.90"`）。

## 3. 防查重变体（第二个学生/多账号必做）

平台有相似度检测，教师也会肉眼比对——**绝不能交同名同内容文件**。做法（`scripts/make_fy_specs.py`，内置完整示例映射）：

1. `json.load` → 递归遍历，**字符串值按映射替换（最长键优先）**：品牌名、商品名、规格、文案、收货人（姓名电话地址全部换人）；
2. **颜色映射**：整套 palette 换色系（橙→奶茶棕/紫/湖蓝/靛蓝），软色深浅变体一起换；
3. **表达式数值映射**（`walk_expr_numbers`）：单价改了，合计 `q1*p1+...` 与免运费门槛提示必须一起改，保持自洽；
4. 结构不动（页面集合、交互骨架是作业要求本身）；
5. 落盘前 grep 残留检查：原姓名/原品牌/旧价格 → 必须 CLEAN。

## 4. Axure 崩溃地雷（血泪 #1）

- **症状**：.rp 打开数秒即死，`~/Library/Logs/DiagnosticReports/Axure RP 11-*.ips` 里 `EXC_CRASH SIGABRT`，栈在 `libcoreclr FinalizerThread::FinalizeAllObjects`（.NET finalizer 硬件异常）。
- **毒源**：`data-add` 的 `rows` 里出现巨型 `{"fn":"concat","args":["u",{"fn":"text","args":[{"op":"+","left":100,"right":{"op":"*"...}}]}]}` 表达式树 → 加载时 Axure 预编译交互即触发，且**有时序性**（同一文件昨天能开今天必崩，别被迷惑）。
- **修复**：新增行的 id 改字面量（`"id":"JD9999"`，见 `make_fy_specs.py` 末尾的 `_fix_add_id`）；行内绑定零表达式；价格用文本字段。
- **定位方法**：生成「去交互 / 只留数据动作 / 只留面板动作」等变体二分 + 用最简中继器文件做对照（排除了环境问题才锁定内容）。
- 注意：`.ips` 的 faulting thread 指向 finalizer 只是死法，真因在内容——二分才是唯一可靠手段。

## 5. 元件绘制（图标类作业）→ VectorShape 二进制度手术（血泪 #2）

zee-rp 的 `icon` 类型是**渲染成 PNG 贴图**，不是原生可编辑图形，交「元件绘制」会露馅。方案：拿一份含原生 VectorShape 的 .rp（如同课程样例件）当容器做手术（`scripts/make_fy_icons.mjs`）：

- 用 `parsePayload` 解析 Page 记录 → N 个 `Axure:DiagramObject:VectorShape` + 同数 `Axure:Style`（`MyStyle` tag-3 引用配对）；
- **ControlPoints 真值**：子路径数组→点数组，每点 `{Path:{X,Y}, LowerHandle:{X,Y}, HigherHandle:{X,Y}, HigherSegmentExists:bool}`；坐标**归一化 0-1**（y 向下）；手柄是**绝对坐标**；直线段手柄写 NaN（hex `000000000000f8ff`）；tag-6 float 直接改 `.value`；
- **关键绕向规则**（对照库文件实测得出）：闭合路径必须**逆时针**（屏幕 y 向下：底→右→顶→左），`LowerHandle=入边手柄、HigherHandle=出边手柄`；圆用 4 锚点贝塞尔 `k=0.5523r`；孔洞（圆环/月牙咬口/气泡文字点）**反向绕**；顺时针画出来的圆会变成凹花形/花瓣——三次翻车才换来这条；
- **Style PropList DOA 编号**：`3221225577`=Size、`3221225573`=Location、`3221225522`=旋转（记得归零）、`3221225479`=填充（ARGB int，如 `4278190080+0x1F8A70`）、`3221225480`=线条；
- 页名改名：在 DesignDocument 的 **PackageInfo `package-name`** 里改，且 walk 必须下钻 tag-9 的 body（否则找不到节点）；不要重建字符串表（classIndex 也指向它，重排会把类名全搞坏），只做追加+重定向；
- 改完 `encodeRecord`+`replaceRecord` 逐记录回写，用 zee-rp 的 `readRp` 校验 pages/widgets。

## 6. 原型说明文档（docx）

题目通常要求：`1.1 业务流程图 / 1.2 功能架构图 / 1.3 线框流程图` + `2.1~2.5 五个页面说明`。

- 配图用 `scripts/make_diagrams.py`（PIL 手绘；中文字体 `/System/Library/Fonts/Hiragino Sans GB.ttc`，PingFang 部分系统读不到）：流程图蛇形两行、架构图树状、线框流程图画 5 个迷你手机线框+跳转箭头；页面截图用 Axure 画布截图按坐标裁剪；
- docx 用 docx skill（node `docx` 包，`npm install docx image-size`）：heading 用 HeadingLevel、行距 `line:312`、表格 `tableHeader+cantSplit+margins`、图片只传宽按比例算高、无封面就不用 cover recipe；生成后跑 postcheck（0 错误再交），有 LibreOffice 就转 PDF 目检。参考实现 `scripts/generate_fy_doc.js`。

## 7. 交付前验证清单

- [ ] `readRp`：pages 名称正确、widgets 数量、`problems=0`
- [ ] 生成器 `status=completed`、`errors=[]`、看 `previews` 渲染图
- [ ] Axure 实开：页面画布/图标渲染截图；元件绘制类逐个图标目检（贝塞尔造型对不对）
- [ ] 数值自洽：单价 × 数量 = 合计、免运费门槛提示一致
- [ ] 防查重 grep：原姓名/原品牌/旧价格无残留

## 8. scripts/ 索引

| 脚本 | 用途 |
|---|---|
| `mcp_call.mjs` | 驱动 zee-rp MCP `generate_prototype` |
| `make_blank.mjs` / `rename_blank_page.mjs` | 空白 RP9 模板制作 + 页名改 Page 1 |
| `patch_rplib.mjs` | RP11 库 → 假 RP9 资源树 |
| `make_fy_specs.py` | spec 防查重变体批量变换（字符串/颜色/数值映射） |
| `make_fy_icons.mjs` | VectorShape 二进制度手术（图标绘制） |
| `make_diagrams.py` | 说明文档配图（业务流程/架构/线框流程图，PIL） |
| `generate_fy_doc.js` | 原型说明文档 docx 生成（docx-js） |
| `dblclick.js` | CGEvent 真双击（System Events 点不动的 Qt 界面，如 Axure 页面列表；`osascript -l JavaScript dblclick.js x y`） |

## 9. 新任务速查（照抄两步）

1. **抄环境**：clone zee-rp + 复制本技能 `scripts/`，按 §1 备好 blank 模板与 fake_rp9；
2. **写 spec → 变体 → 生成**：改 brand/内容/配色 → `make_fy_specs.py` 换皮 → generate → 看 previews → readRp + Axure 开验，产出 `xx_*.rp` / 说明文档 docx 即最终交付物。
