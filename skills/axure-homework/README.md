# Axure 原型工具

从 RP/1 生成独立的 RP9 或 RP11 文件，检查已有工程的对象引用，在副本上做有明确目标的修复。默认生成 RP9。修改已有工程时保留原格式。实际操作和界面验收见 [SKILL.md](SKILL.md)。

## 安装与验证

本项目在 macOS 上验证。需要 Node.js 20 或更高版本、Python 3 和目标版本的 Axure 资源。文档配图还需要中文字体，可设置 `AXURE_FONT`。

```sh
npm ci
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r scripts/zee-rp/requirements.txt
npm run doctor
npm run doctor -- 11
npm test
npm run test:integration
```

`doctor` 检查依赖、空白模板和 `Default.rplib` 版本。`npm test` 包括对象图变异、删除、保护原件、MCP 通信、UI 规则、配图和 DOCX 回读。没有安装 RP9 时，依赖官方 `RP9 Tour.rp` 的用例会跳过，可设置 `AXURE_RP9_TOUR` 指向这份原生示例。`npm run test:integration` 需要两个版本的模板和资源，实际启动 MCP，分别用文件和内联 spec 生成预约原型，回读页面、元件、动作、面板、几何及跨记录引用。测试结束后清理临时目录。

### 模板选择

`generate_prototype` 从源码顶层 `target` 读取版本，省略时使用 9。按下列顺序查找，命中无效模板立即报错。

1. 全局 `AXURE_BLANK_TEMPLATE`。双版本运行前应检查是否有遗留设置。
2. `AXURE_BLANK_TEMPLATE_RP9` 或 `AXURE_BLANK_TEMPLATE_RP11`。
3. 本项目 `templates/blank_rp9_p1.rp` 或 `templates/blank_rp11_p1.rp`。
4. `~/Library/Application Support/zee-axure/templates/axure-rp9-blank.rp` 或同目录 RP11 对应文件。

模板要求一个名为 `Page 1` 的空页面，版本匹配，无元件、交互、面板状态、母版或审计错误。模板来源应为目标 Axure 新建并另存的工程，保存后重新打开验证。RP9 动态面板名默认用 `*`，可用 `AXURE_PANEL_TEMPLATE_NAME` 指定。不要把 11 版示例重命名后当作 9 版资源。

## 用预约示例生成新工程

从项目根目录依次执行。每次使用独立目录，保留生成结果、审计报告和预览，任一步失败先看对应诊断。

```sh
spec="$PWD/scripts/zee-rp/examples/rp-language/booking.json"
out="$(mktemp -d)"
node scripts/check_ui_quality.mjs "$spec"
node -e 'const [source,dir]=process.argv.slice(1); require("node:fs").writeFileSync(dir+"/args.json",JSON.stringify({source,output:dir+"/booking.rp"}),{flag:"wx"})' "$spec" "$out"
node scripts/mcp_call.mjs generate_prototype "$out/args.json" --result "$out/result.json"
node scripts/audit_rp.mjs "$out/booking.rp" --json > "$out/audit.json"
node scripts/check_ui_quality.mjs "$spec" --rp "$out/booking.rp"
printf '%s\n' "$out"
```

参数文件里的 `source` 与 `output` 均为绝对路径。文件型源码可以是 JSON 或 `.rp1`，内联 JSON 用 `spec`。界面检查器接收 JSON。CLI 参数文件的相对路径从 `scripts/` 解析，`--result` 相对当前工作目录解析。不指定 `--result` 时，驱动将独立的结果路径写到 stderr。默认超时 120000 毫秒，可通过 `--timeout-ms` 设置。生成强制关闭覆盖，已有输出、基线或冲突的构建目录都会阻止执行。使用新路径重试。

生成成功要求进程正常结束、工具返回 `completed`、路径一致且存在独立非空文件。结构与界面检查是独立步骤。`check_ui_quality.mjs` 展开组件、动态面板和中继器，校验图片、占位色块、常见数量控件和固定金额。相对图片从 spec 所在目录查找。`--rp` 读取文件中的矢量样式和曲线手柄，读取失败会报错。金额表达式的业务含义仍需在浏览器核算。

## 隔离打开与本地发布

在 macOS 上安装目标版本 Axure 和 Swift，给执行命令的终端授予辅助功能权限。Qt 自绘发布框还需要屏幕录制权限。用上节生成的样本执行以下命令，发布时保持前台窗口和剪贴板空闲。

```sh
node scripts/axure_open.mjs "$out/booking.rp" --publish-local > "$out/publish.json"
node -p 'JSON.stringify(require(process.argv[1]), null, 2)' "$out/publish.json"
```

脚本先审计输入，再创建独立临时目录、短文件名副本和空输出目录。它用 `open -n` 和独立的 `HOME`、`CFFIXED_USER_HOME` 启动匹配版本，原进程中的恢复对话框、备份和文档保持原样。省略 `--publish-local` 只打开副本。临时目录由调用者保管，交付前把所需文件移到长期目录。

自动发布只在唯一、未编辑且路径匹配的文档上操作。优先用辅助功能接口确认本地菜单、项目、目录和按钮。隔离实例里的 Qt 自绘框通过两次本机文字识别、复制完整路径复核和落点检查确认，临时使用并还原剪贴板。当前识别英文 `Publish Locally`。窗口遮挡、失焦、目录不符或遇到恢复、升级、保存、云发布等提示时会停止。隔离范围为文档和用户目录，桌面仍然共享。

成功要求退出码为 0、`status` 为 `completed` 且 `publication.ok` 为真。脚本核对页面包 ID、生成时间、HTML、数据脚本、清单引用及页面直接引用的本地资源，连续两次采样稳定才结束。保留返回的 `file`、`output`、`sinceMs`，分别对应副本、发布目录和发布前时间戳。若自动化中止，先检查 `reason` 和已有文件，避免重复发布。

| 命令 | 用途 |
|---|---|
| `npm run axure:publish -- inspect --version 9` | 只读查看该版本实例与窗口。也可将 `--version 9` 换成工程绝对路径 |
| `npm run axure:publish -- publish /abs/work.rp --output /abs/empty` | 对已打开的副本使用辅助功能接口。遇到不可读的 Qt 控件会暂停 |
| `npm run axure:publish -- watch /abs/work.rp --output /abs/empty` | 在手动点击本地发布前启动，只检查文件，默认等待 120 秒 |
| `npm run axure:publish -- verify /abs/work.rp --output /abs/html --since-ms "$sinceMs"` | 复查已完成的一次标准 Axure HTML 发布。时间戳取自该次发布前，单位毫秒 |

## 用同一份场景验证模拟和真实页面

```sh
spec=scripts/zee-rp/examples/rp-language/booking.json
scenario=examples/verification/booking.scenario.json
node scripts/verify_interactions.mjs "$spec" "$scenario"
html=$(node -e 'const r=require(process.argv[1]); if(r.status!=="completed" || !r.publication?.ok || !r.output) process.exit(1); process.stdout.write(r.output)' "$out/publish.json")
node scripts/verify_interactions.mjs "$spec" "$scenario" --html "$html"
```

`--html` 使用本次发布返回的 `output`。真实页面验证需要 Chrome 或 Chromium，可指定 `CHROME_BIN`。只对可信的本地发布包运行，脚本会启动临时浏览器和仅监听回环地址的 HTTP 服务。每次运行关闭浏览器并清理临时配置。

- 只给 RP/1 JSON 时输出编译诊断、变量与元件的读写关系、页面可达性。加入场景后逐步模拟事件、条件、动作和绑定刷新。加 `--html` 时再按同样步骤操作发布页，分别输出 `simulation` 和 `browser`。有失败就返回非零退出码并记录步骤、预期和实测值。异步更新只重读状态，事件仅触发一次。
- `observe` 把名称映射到 `{"page":true}` 或元件的 `text`、`value`、`visible`、`enabled`、`state`。纯模拟还支持 `{"variable":"name"}`。`number:true` 将纯数字文本转为数值。中继器观测或动作可给 `rowIndex`，按当前可见行从 0 计数。
- `steps` 可检查初始状态，也可指定 `event`、`target` 和 `expect`。支持 `click`、`load`、带 `value` 的 `input` 或 `change`。`expect` 写独立预期，`invariants` 在每一步后都必须为真。表达式支持 `{"ref":"名称"}` 和三项数组，例如 `[">=",{"ref":"stock"},0]`。支持四则运算和 `== != < <= > >=`，严格比较，金额可用整数分避免浮点误差。
- 文本框的 `input` 使用 Chrome 键盘事件替换内容，`change` 还会移出焦点。RP9 会在按键事件中更新占位状态。表单场景应同时检查输入值和提交结果，避免输入框显示文字而条件仍读到空值。
- `browser.start` 写起始页 ID，`pages` 把页 ID 映射到发布文件名，`widgets` 把元件路径映射到唯一 CSS 选择器，也可按页 ID 分组。指定行号时选择器键写作 `items/pick[1]`。新业务把预期、操作和选择器写在场景文件里。覆盖数字只统计场景执行到的步骤和断言。

[订单示例](examples/verification/order.json)与[订单场景](examples/verification/order.scenario.json)覆盖双商品、零值保护、门槛、重复领券、跨页结算及返回改量。[预约场景](examples/verification/booking.scenario.json)覆盖第二个组件实例、跨页传值、空值校验、提交及复位。模拟器只支持已实现的 RP/1 动作，未知动作报错。业务规则仍需独立给定，缺少场景时只做静态分析。

`check_ui_quality.mjs --profile auto` 保留原有商城启发式提示，`generic` 仅检查通用界面，`commerce` 主动检查金额。三种模式均与场景运行器独立。

## 审计与修复

```sh
node scripts/audit_rp.mjs project.rp --json
```

退出码 0 表示通过，1 表示审计失败，2 表示命令或文件读取出错。`parseErrors`、`coverageIssues`、`danglingObjref`、`danglingExtref`、`synthPages` 任一非空都会失败。`synthPages` 针对 RP9 元件上的 `Error` 特征，仅提示可能需要排查的来源，不能单独证明崩溃原因。`orphanPaths`、`styleIssues` 和 RP11 的原生 `errorFields` 供复核。`crossRecordRefs` 列出成功解析到其他记录的元件引用。

下表的命令均以 `node scripts/<命令>.mjs <输入> <新输出>` 开头。输出目录需已存在并支持硬链接。修复前后各审计一次，输入解析不全、版本改变或产生新损坏时中止。中间副本允许保留原有问题，每步都要复查。删除命令会删除实际内容，只用于隔离故障或明确要求的修改。

| 命令 | 追加参数 | 行为 |
|---|---|---|
| `fix_one`、`fix_state1`、`fix_paths3` | `映射.json` | 三个兼容入口，只修改确认悬空的交互路径 |
| `strip_error_one`、`strip_error_all` | 前者传页面名，后者无参数 | 限元件的布尔 `Error=false`。全文件模式覆盖页面与面板状态。RP11 实验需显式 `--allow-rp11` |
| `strip_dp`、`strip_textbox`、`strip_imagebox` | `页面名` | 删除指定类型及相关引用，遇到未知入边中止 |
| `strip_page_im`、`clear_login` | `页面名` | 分别移除页面级交互、清空该页元件 |
| `strip_login_part` | `page或all 页面名` | 仅页面交互或同时清理元件交互 |
| `strip_dup_login` | `页面名` | 清理交互与动态面板 |
| `clone_matchinfo` | `页面名 源样式ID 目标样式ID` | 同一页内补齐目标缺少的 MatchInfo |
| `make_blank`、`rename_blank_page` | `[9或11]` | 前者只校验并复制空模板，后者只把唯一空页命名为 Page 1 |
| `trim_drive` | 无 | 仅限首条页面记录为空的实验文件，保留首个页面记录 |
| `patch_rplib` | 无 | 两条路径须为 `.rplib`，只统一库页名称大小写，保留版本 |

映射示例为 `[{"record":8,"holder":99,"from":987654,"to":42}]`。前三项取自 `danglingExtref` 的 `record`、`holder`、`target`。`to` 是源记录 GUID 表里从 1 开始的槽位，必须唯一指向预期元件，面板动作还要求目标为动态面板。示例数值来自测试夹具。找不到有证据的对应关系时，在 Axure 里重建交互。

## 维护与资源

- 程序入口在 `scripts/`。`src/core/` 处理对象图、模板和文件提交，`src/audit/` 负责判定，`src/repair/` 负责变换，`src/generate/` 管理 MCP，`src/quality/` 检查界面。
- `scripts/zee-rp/` 是 MIT 许可的 `return_rp@1.4.5` 运行时快照，基于 `5891d1700b044dbdd79512aaa0cd1e874059f4d7` 与原工作区的 `axvg.mjs`、`ix-actions.mjs`、`native-scene.mjs` 修改。保留 [许可证](scripts/zee-rp/LICENSE)。仅在根目录安装依赖，子目录的上游构建、开发和测试脚本不属于本项目验证流程。
- 更新快照时要保留原有圆角与交互修复，复核本地 `native-scene` 的 RP9 Error 字段、`trim-to-single-page` 的缩略图与清单保留、`mcp-tools` 的 RP11 内联参数及 `booking.json` 的再次预约状态复位。运行时以 `.mjs` 为准。
- `tests/fixtures/quick-win-rp11.rp` 是多页测试样本。`legacy/` 只存放重构前的说明、旧结果、示例和改过名字的 RP11 资源，程序不从这里取模板或调用结果。
- `make_icons.py`、`make_diagrams.py`、`make_fy_specs.py`、`make_fy_icons.mjs`、`generate_fy_doc.js` 各自支持 `--help`。用新目录生成图片，按项目指明截图、字体与文档输出路径。FY 脚本保留原商城的专用内容与结构约定。
