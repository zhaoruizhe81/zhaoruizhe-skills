# xxt-automation

Agent 调用约定见 [SKILL.md](SKILL.md)。使用 `xxt start 1 --background --json` 启动后台进程，使用 `xxt status --json` 查询，`xxt report --json` 获取章节明细，`xxt logs --tail 20 --json` 查看日志。后台启动会等待会话锁和首次任务写入。终端无需交互。

需要 Node.js 22.13.0 或更新版本，使用内置 SQLite 和 Playwright 控制的 Chromium。首次安装使用 `npm ci`、`npx playwright install chromium`、`npm link`。不做全局链接时可用 `node bin/xxt.js` 替代 `xxt`。

## 浏览器和声音

默认使用**无头浏览器并静音**，适用于密码登录、查询、扫描、播放、重连和新进程恢复。静音作用于本次启动的 Chromium，覆盖新页面及嵌入播放器，不影响系统音量。手动登录、扫码登录和 `--wait-verification` 需要本人操作，会打开静音窗口。

| 目的 | 命令 |
|---|---|
| 默认后台播放 | `xxt start 1 --background --json` |
| 显示窗口，保持静音 | `xxt start 1 --background --headed --json` |
| 无头播放并允许声音 | `xxt start 1 --background --sound --json` |
| 显示窗口并允许声音 | `xxt start 1 --background --headed --sound --json` |

`--headed` 和 `--sound` 独立生效，仅用于本次启动。`--background` 只控制进程是否留在后台。`doctor --json` 显示本次检查的 `headless` 和 `muted`，`status --json` 显示任务启动时的设置，旧记录或没有任务时为 `null`。允许声音后，网页播放器本身仍可能静音。

```sh
xxt init
xxt doctor
xxt login
xxt list
xxt start 1,3
```

## 登录与在线检查

登录跳转完成后，程序会在新的浏览器上下文中恢复候选会话，重新打开个人空间，核对账号身份及可见的课程入口、课程卡片或空列表。复核通过后才替换旧会话。检查从页面加载完成后开始，至少观察 1 秒，最多等待约 5 秒识别页面内容。页面结构未识别时返回 7，保留已有会话和队列。自动重登与 `auth status` 也会检查延迟出现的过期提示。

登录、课程、播放和作业页面共用验证识别逻辑。隐藏的嵌套 iframe、透明模板、空验证码容器和课程标题中的验证术语不作为验证依据。屏幕下方仍可滚动到的题目保留原顺序。遇到可见验证时交由本人处理。

`xxt login` 打开官方页面等待手动登录。`xxt login --qr` 将二维码滚动到可见区域。密码登录使用单行标准输入，保留前后空格。下面的 Bash 示例隐藏键盘输入，子 shell 退出时清除变量。

```bash
(
  read -r -p '账号 ' username
  IFS= read -rs -p '密码 ' secret
  printf '%s\n' "$secret" | xxt login --username "$username" --password-stdin --wait-verification --json
)
xxt auth status --json
```

Agent 用子进程的 stdin 管道传入密码并关闭输入流。用户名会出现在进程参数中。密码登录默认遇验证返回 4，加 `--wait-verification` 后保留窗口等本人完成，登录等待上限 5 分钟。密码错误或平台限制返回 3，参数错误返回 8。使用 `--account` 时，所有命令都指定同一别名。

默认仅保存浏览器会话。密码登录时显式加 `--remember`，才将凭据写入系统钥匙串并开启自动重登。已有安装先运行 `npm ci` 安装新依赖。系统凭据服务不可用时会报错，无明文回退。每次启动业务浏览器前额外检查个人空间，识别到过期时尝试重登一次，身份必须与原会话一致。密码错误、身份不符或需验证时暂停自动重登。操作中途失效不会自动重放，尤其要先核对作业保存或提交结果。

`xxt auth status --json` 在线读取课程列表并核对身份，不触发重登。`authenticated` 为 `true` 表示已确认，`false` 表示缺少会话或认证失效，`null` 表示验证或网络等原因导致状态未知。`remembered` 表示本地有钥匙串引用，`autoLogin` 表示自动重登已启用。`xxt auth forget` 删除该引用和对应凭据，保留会话及任务。成功登录时未加 `--remember` 也会清除旧凭据。`xxt logout` 同时移除凭据和本地会话。迁移或删除数据目录前先执行 `auth forget`。

`xxt list 英语` 按名称过滤，保留全局编号。`xxt start 英语` 需要唯一匹配。编号对应最近一次列表，换课或链接失效后先运行 `xxt list`。`xxt start --all` 会重新获取课程。新启动的队列会替换上一次任务记录。

## 按任务点处理一门课

账号空闲时先扫描。只查已有进度用 `status` 或 `report`，不需要另开浏览器。以下示例先扫描第 1 门课，再从本地索引中挑出一份课件。

```sh
xxt scan 1 --json
xxt tasks --pending --queue agent --json
xxt next --type pdf --json
```

`next` 返回 `task` 或 `null`，只查看，不锁定任务。按返回的 `task.id` 设置下文的 `id`。这个标识绑定平台身份、课程、班级和具体内容，与选课编号、章节 ID、作业 ID 分开使用。

```sh
xxt task "$id" --json
xxt fetch "$id" --json
printf '%s\n' '{"text":"需复核第三页的推导"}' | xxt draft "$id" --stdin --json
xxt verify "$id" --json
xxt report --diff --json
```

| 命令 | 数据来源及结果 |
|---|---|
| `scan 1,3` 或 `scan --all` | 在线读作业列表和章节目录，逐个打开未完成章节，包括零标记章节。跳过标题含“限时”或“考试”的章节。打开页面可能产生浏览记录。 |
| `tasks`、`next` | 本地筛选，可组合 `--course 123:456`、`--type quiz`、`--queue agent` 和 `--pending`。`--pending` 包含所有未确认完成的状态。`next` 按记录顺序取首个 `pending`、`retry`、`paused` 或 `manual` 项。 |
| `task <id>` | 本地读取内容、断点、草稿和最近 20 次状态变化。 |
| `fetch <id>` | 在线重新定位，取回可见内容、测验题目或作业详情和附件。`changed=true` 时按 `ids` 重查任务再继续。已完成章节仅回查目录。打开作答页前先核对计时要求。 |
| `draft <id> --stdin` | 只写本地。接受非空 JSON 对象，最多 100000 个字符。仅限可编辑的 `agent` 项。测验沿用下文的答案格式，须匹配已缓存的题目指纹、题数及选项。 |
| `verify <id>` | 在线回查。`scope=chapter` 依据整章完成图标，`scope=work` 依据同一作业的提交或批阅状态。`confirmed=false` 表示尚未确认。 |
| `report --diff` | 在当前播放快照外附加本地 `learning`。`courses` 汇总已读目录，`counts`、`byCourse` 按任务统计，`differences` 列出待确认、待复核、失败、受阻项，`runs` 和 `errors` 分别保留最近 20 条供查询。 |

仅同步目录和独立作业可加 `--catalog-only`。跳过独立作业用 `--chapters-only`。两项同时使用只查目录。`scan` 默认两次主要导航间隔至少 5 秒，可用 `--interval 2` 至 `--interval 300` 调整。验证时用 `--wait-verification` 等待本人。`finished` 表示扫描是否完整，`issues` 记录缺项，`scanned` 是已记录的扫描步骤数。`scan --all --resume` 仅续接相同账号、课程顺序及两项范围开关的未完成扫描。已完成部分沿用快照，未完成的课程会重读目录再按章节 ID 继续。去掉 `--resume` 从头同步。

### 三个队列与完成依据

| 队列 | 内容类型 | 处理方式 |
|---|---|---|
| `playback` | `video`、`audio` | 由 `start` 或 `resume` 串行播放，同一章可有多个断点。 |
| `agent` | `pdf`、`ppt`、`article`、`quiz`、`homework`、`experiment`、`discussion` | 提取材料，供 Agent 阅读或写草稿。独立作业有 `workId`，章节内任务有 `chapterId`。 |
| `manual` | `external`、`exam`、`verification`、`unknown` | 外链、考试、验证及未识别内容交由本人核对。仅扫目录时的占位项会在识别出具体内容后被替换。 |

队列是同一索引的三个视图。同一账号的在线操作共用会话锁，播放时可离线查任务、读题或存草稿。`scan` 不启动播放，`fetch` 和 `draft` 不提交答案。PDF、PPT 仅下载页面中可见、可信且能定位的直链，单文件上限 64 MiB。`materials=[]` 可能表示平台仅提供预览。图文正文每项最多保留 4000 个字符。

任务可能处于 `pending`、`running`、`paused`、`retry`、`manual`、`drafted`、`review`、`blocked`、`unconfirmed`、`failed` 或 `done`。播放结束、题目填答和本地草稿均不增加完成章节数。章节内各项共用目录的完成依据，无法单独证明每份材料均已阅读。已完成章节重新变为未完成，或已起草的测验指纹变化时，先复核 `review` 项。目录统计与任务统计不要相加。只同步过部分课程时，报告也只覆盖本地已知范围。

### 从人工待办定位到具体任务

```sh
xxt report --summary --blockers --quiz --json
xxt diagnose --manual --json
xxt diagnose --failed --json
xxt backlog --type quiz --course 123:456 --json
xxt retry --plan --failed --json
```

以上命令离线读取队列和现有索引，可在播放期间使用。`diagnose` 和 `backlog` 默认列出所有未确认项。`--manual` 包括原队列标注人工处理的章节及需要本人处理的项目。`chapters` 按章去重，`count` 按任务计数。一章可能同时有未播音频、PDF 和测验。查 `reason`、`reasonText`、`evidence`、`confidence` 和 `nextAction`，结合 `retryable` 与 `requiresHuman` 决定下一步。旧队列还没有索引的条目可能是 `id=null`。

`report --summary` 按课程、原因和队列汇总。`--blockers` 列出需本人操作、失败、未确认、待复核及未识别的具体项。`--quiz` 只列索引中的待处理测验。`--coverage` 可单独使用，`coverage.chapters` 的分母仅包含目录已知的课程，`unknownCourses` 和 `zero` 分别统计未知课程和无完成图标的零标记章节。`coverage.tasks.processed` 统计索引中已完成、已起草、待复核、待确认或本地已播完的任务。两种 `rate` 都按 0 到 1 计算，分母为零时返回 `null`。缺少平台任务点总数时 `taskPointRate` 保持 `null`。

账号空闲时可用 `xxt diagnose --manual --online --json` 重读相关页面。`xxt verify --pending --json` 按课程合并目录及作业列表请求，按章或作业回查，无需逐条打开答题页。检查 `results`、`skipped` 和 `issues`。这些批量操作及测验采集支持 `--course 123:456` 和 `--interval 2` 至 `--interval 300`，默认间隔 5 秒。

### 多个 Agent 分工

`xxt next --queue agent --claim --by reader1 --ttl 900 --json` 原子认领一项，返回 `task` 和 `lease`。认领者名称限 1 至 64 个字母、数字、下划线或短横线。租期 30 至 86400 秒，默认 900 秒。`task=null` 表示当前没有符合条件的可领项。正常查看省略 `--claim`。

将 `lease.token` 私下交给同一进程的 `xxt draft <id> --stdin --token <token> --json`，保存后自动释放。中途放弃用 `xxt release <id> --token <token> --json`。到期后其他 Agent 可以认领，旧凭证失效。认领只协调本地任务，不占浏览器。

### 离线提取课件

`xxt materials --pending --course 123:456 --json` 列出课件和图文。用 `xxt extract <id> --json` 读取本地材料。没有文件时，等账号空闲后用 `xxt fetch <id> --json` 下载，再执行提取。PDF、PPT、PPTX 分别依赖 `PyMuPDF`、`olefile`、`defusedxml`。可在已激活的虚拟环境中执行 `python3 -m pip install PyMuPDF olefile defusedxml`，确保调用 CLI 的 `python3 -I` 能导入这些包。单纯阅读图文无需安装。

`pages` 提供页号、标题、文字和图片数量，PPTX 还可包含表格和备注。`summary` 为正文摘录。每份最多 500 页，解析超时 15 秒。检查 `truncated` 和 `diagnostics`。`parser-unavailable` 表示缺少解析环境，`possible-scan` 表示疑似扫描版，需读图。文件缺失或疑似扫描版返回退出码 2，不自动 OCR，不会因为提取成功就标记章节完成。

## 作业、实验和附件

```sh
xxt works 1,3 --pending --json
xxt works --all --json
xxt work 1 12345 --json
xxt work 1 12345 --submit 12345 --json
xxt work 1 12345 --question 2 --file ./报告.pdf ./源码.zip --json
xxt work 1 12345 --question 2 --existing 报告.pdf 源码.zip --submit 12345 --json
```

示例中的 `12345` 是 `courses[].works[].id`。每次重新查询在线课程，确认课程名、班级和作业 ID。同一账号的播放任务占用会话时需先结束该任务。`works` 只扫描列表和章节。`--pending` 包括未交和待重做等状态，可能包含已经截止的作业。`works[].lab` 按作业标题识别，`labs` 按章节名中的实验、实训、上机、实践报告、实操筛选，保留章节完成标记。它们是候选项，未覆盖独立实验平台。`labs=null` 表示目录读取失败。

`works`、`todo`、`scan` 和 `work` 共用列表读取逻辑。`eval-list` 互评入口参与分页计数，结果只保留普通作业。即使互评与原作业同名或共用 ID，也按普通作业地址打开和回查。仅有互评时 `works` 为空数组。

`work` 默认查看题干、作答时间、图片数量、可识别的参考附件名和逐题附件入口。`preview` 和 `view` 仅供查看。`dowork` 会打开作答页，限时任务需先核对平台规则。

选词填空题的 `questions[].type` 为 `word-fill`。`text` 包含题头和题干，`stem` 保留代码换行并按题内顺序标记 `【空1】` 等位置。`wordBank` 给出候选词的 `label` 和 `text`，`blanks` 给出每空的 `number` 和已选标签 `selected`。空白或未核实的选择为 `null`。`work.blankCount` 和 `work.filledCount` 汇总全卷选词填空的空数与已核实数。题干、词库或空位缺失时退出 7。

**`--submit` 后重复作业 ID 会正式提交整份作业。** 示例中的各条写入命令是独立用法，按需选择。

- 已在平台暂存纯答案时，单独用 `--submit 12345`，不指定题号。命令重新打开作答页，逐题核对可见答题状态，既不填答也不上传。有空缺、控件不明或状态变化时停止。`answered=true` 表示检测到已填写，答案正确性需另行核实。
- `--file` 在指定题目上传并暂存，多题必须指定题号。单文件上限 500 MB。`--existing` 对照该题已暂存的全部附件名，名称一致不代表内容一致。正式提交附件时 `--submit` 可与这两项中的一项组合。
- 提交后新开页面回查同一作业。以 `submitted=true` 且 `verified=true` 为准。结果不确定时退出 4，先在网页核对，避免重复上传或提交。

### 截止时间、文件要求和素材

`todo` 和 `works` 默认在打开作业列表、作业详情和章节目录这几次主要导航之间至少间隔 5 秒。用 `--interval 10` 可调为 10 秒，接受 2 至 300 秒整数。间隔只控制扫描导航，页面自身的资源加载和翻页仍由浏览器处理。下载文件存放在作业目录的 `materials/` 中，单文件上限 64 MiB。

`todo` 每扫完一门课更新 `progress.json`。默认遇验证返回 4，查看 `verification.type`。加 `--wait-verification` 可在可见窗口等待本人操作最多 5 分钟，期间只检查页面变化。验证消失后重新读取当前课程一次。再次遇验证时停止。等待提示写入 stderr，stdout 仍只输出最终 JSON。

```sh
xxt todo --interval 10 --wait-verification --json
xxt todo --resume --interval 10 --wait-verification --json
```

第二条用于恢复中断扫描。请保留原账号、相同选课范围和 `--details` 设置。若课程标识或顺序变化，恢复会停止。已扫描的课程沿用上次快照，重新扫描时去掉 `--resume`。`todo` 与 `scan` 独立保存扫描进度。上传和提交不参与自动重试。

```sh
xxt todo --json
xxt todo 1,3 --details --json
xxt work 1 12345 --download --json
```

`todo` 默认扫描本账号全部课程的作业列表和实验章节，不进入作答页。`tasks` 按已知截止时间升序排列，未知置后。`deadline` 是 UTC 时间，`expired=null` 表示未知。按北京时间解读平台文本，缺少年份时按最近日期估算，剩余时长也只用于估算。旧学期任务以原始 `period` 和平台状态为准。`issues` 列出读取失败的课程或作业，非零退出时也要检查已返回的数据。

`--details` 逐项打开待处理作业，可能进入计时作答页。`requirements` 按题列出候选格式、命名原文、数量和依据。数量有歧义时为 `null`。提交前请核对原题。`--download` 独立下载题图与参考附件，压缩包原样保存，不自动解压。无法取得的文件会在 `materials` 中单列错误，退出码为 2，已下载文件保留。

命令返回 `directory`。账号目录下 `workspace/<身份摘要>/todo.json` 是最近一次全量结果，`selection.json` 是最近一次选课结果。每份作业使用 `<课程ID>-<班级ID>/<作业ID>/`，扫描写 `task.json`，下载写 `manifest.json`。清单按最新一次更新，同名素材另存。退出登录保留本地文件。暂存成功后在新页面核对题目附件名，提交后重新读取同一课程的作业状态。只有回读成功才返回 `verified=true`，不确定时请核对网页，不要重复提交。

## 多账号与独立任务

旧命令默认操作 `default`，数据仍在 `XXT_HOME` 根目录，无需迁移。新增账号存放在 `XXT_HOME/accounts/<别名>/`，目录直接作为本地索引。每个账号独立保存会话、配置、课程、队列、控制指令、锁和日志。不同账号可并行运行，同一账号一次只运行一个队列。

```sh
xxt account add student01 --json
xxt account list --json
xxt login --account student01 --json
xxt list --account student01 --json
xxt start 3 --account student01 --background --json
xxt status --all-accounts --json
xxt pause --account student01 --json
xxt resume --account student01 --background --json
xxt stop --account student01 --json
```

别名限 1 至 64 位小写字母、数字、下划线或短横线，以字母或数字开头。重复添加保留数据。所有单账号命令都支持 `--account`，没有隐式切换。切换别名保留其他账号的任务。`logout` 仅清理所选账号的会话、课程、任务和控制文件，保留别名、配置和日志。

`account list` 与 `status --all-accounts` 只读取本地记录。`hasSession` 不保证在线有效。汇总时若某个账号的数据损坏，命令返回非零退出码，`accounts` 数组仍包含其他账号状态和故障行的 `errorCode`。别名隔离用于避免操作串号，同一操作系统用户仍有权读取各目录。

### 并发限制

`xxt limits --json` 返回同一 `XXT_HOME` 下的任务上限 `maxRunning`、已占用数 `running` 和剩余名额 `available`。默认上限为 3。`xxt limits --max-running 2 --json` 将上限持久化到根目录 `capacity.json`，支持 1 至 32。前台、后台、暂停和等待人工的队列都占名额。登录、查目录和查询状态不占名额。缩小上限保留已有任务，名额用完时新任务返回 5，保留原队列。进程退出后按 PID 存活情况回收名额。

## 运行与恢复

**短暂停顿优先用 `pause`。** 音视频播放期间暂停会保留浏览器和当前位置。停止后再启动进程可以恢复队列，但播放器可能从头播放。前台运行时请在另一个终端执行控制命令。

| 场景 | 操作 | 如何确认 |
|---|---|---|
| 短暂停顿 | `xxt pause --json`，随后 `xxt resume --background --json` | 音视频播放期间沿用原 `runId` 和窗口。导航期间暂停会关闭窗口，继续时重读目录。 |
| 关闭浏览器并保留队列 | `xxt stop --json` 或前台按 Ctrl+C | 用 `xxt status --json` 等待 `active=false`。 |
| 继续已停止或中断的队列 | `xxt resume --background --json` | 核对新 `runId`，再查 `status`。异常退出后锁可能需要约 10 秒才失效。 |
| 重新选课 | `xxt start 3 --background --json` | 新任务会替换上次队列及断点。 |

`xxt list` 同时显示叶章节完成数和目录中的数字标记。正数按章节数和标记合计分别展示。明确标为 0 的章节默认不自动打开，也不计入已完成。若只剩这类章节，任务仍显示未全部完成，请在课程页面核实。没有数字标记且未显示完成的章节仍会尝试打开。

音视频按正常速度播放。普通模式遇到文档、讨论和验证时会等待本人操作。需要现场操作时可在启动前加 `--headed`。已有窗口时处理后执行 `xxt resume`，验证后程序重新检测当前页面。无头任务没有可点击的窗口，需要切换时执行 `xxt stop --json`，确认 `active=false` 后执行 `xxt resume --background --headed --json`。新进程会重读目录，平台可能重新生成验证或重置播放位置。暂停后直接继续会沿用原有浏览器设置。

### 章节测验和连续播放

已有部分课程队列时，用 `xxt stop --json` 停止，确认 `active=false` 后执行 `xxt resume --all --media-only --background --json`。它会重新同步课程，按课程和班级匹配旧队列、保留顺序与断点，再追加其余课程。旧课程缺失时退出并保留原任务。实际续播位置取决于平台播放器。

`xxt start 3 --background --media-only --json` 连续播放，文档、讨论、外链和未识别的普通任务保留在 `courses[].manual`。登录或安全验证仍需本人处理。已停止的队列用 `xxt resume --background --media-only --json`，再次重启时 `--no-media-only` 退出该模式。

默认 `--quiz-mode defer` 先播放同页媒体，再尝试采集可见测验，保留到 `courses[].quizzes` 后继续。采集失败仍记录章节 ID。`--quiz-mode wait` 会停在测验，`xxt skip --json` 只放行当前等待的测验。跳过不计完成，队列结束时可能是 `incomplete`。更改模式需要先停止工作进程。

```sh
xxt quiz 123:456 789 --cached --json
xxt quiz 123:456 789 --answers-stdin --draft --json < answers.json
xxt quiz 123:456 789 --answers-stdin --json < answers.json
```

这里 `123:456` 是 `courses[].id`，`789` 是章节 ID。去掉 `--cached` 在线读取，在线操作需账号空闲。`visual=true` 时按 `image` 查看本地截图。答案输入示例为 `{"courseId":"123:456","chapterId":"789","fingerprint":"读取结果中的指纹","answers":[["A"],["B","C"]]}`。按题号顺序填入所有选项，判断题也按实际键值。`--draft` 只保存本地，返回 `draft` 文件路径。题目和草稿位于账号工作目录，退出登录后仍保留。

```sh
xxt quizzes check --pending --json
xxt quizzes collect --missing --json
xxt quizzes next --json
xxt quizzes --review --json
```

只有 `collect` 联网，按章补采，先检查 `refresh.results` 和 `issues`。带 `--missing` 时，返回的列表仍按缺失项过滤。`check` 检查缓存、题数、指纹和必需截图。`next` 读取首份未认领且 `ready` 的测验，`next --review` 读首份 `review` 测验。两者都不认领。多份测验按 `quizId` 独立保存，使用 `xxt task <id> --json` 逐份查看，草稿带对应的 `quizId`，通过 `xxt draft <id> --stdin --json` 保存。填空按空位顺序提供字符串数组，选词填空用词库标签，简答用单个字符串组成的数组。阅读材料查看 `passage` 和 `subNumber`。缺题或截图缺失时先补采。

保存草稿时会再次检查题目和必要截图。截图丢失、文件为空或路径指向缓存目录外时，先重新采集。草稿可附 `analysis` 数组，每题对应一条，例如 `{"explanation":"由定义可知","source":"课件第 3 页","confidence":"medium","needsReview":false}`。`confidence` 取 `high`、`medium` 或 `low`。低置信度、标注 `needsReview` 或题目指纹变化都会转入复核。CLI 不内置模型，由调用它的 Agent 阅读和判断答案。

`stage` 区分发现与采集（`discovered`、`collecting`、`partial`、`ready`）、草稿（`drafted`、`review`）、页面操作（`filling`、`filled`、`saved`、`submitted`、`unconfirmed`）及 `failed`、`blocked`、`done`。仅对唯一、完整、控件可核实的单选、多选和判断测验在线填答。`verified` 只表示当次核对，程序会重开页面检查 `saved`。保存未核实返回 2。仅在本人明确要求提交该份时加 `--submit 789`。点击前先持久化待确认状态，提交后重读目录。目录未完成时保留 `unconfirmed` 并返回 4，先核对平台，不重放提交。多份、考试、限时和控件不明确的题目由本人处理。

### 如何判断是否续播成功

新进程恢复时重新扫描原队列，跳过平台确认完成的章节。平台已有播放位置优先。只有课程、班级、章节、媒体类型、标识和时长匹配，且播放器从零开始并允许定位时，才尝试使用本地断点。标识会忽略部分临时签名参数，来源不明、标识冲突或时长变化时放弃定位。同章有多个媒体时，先恢复未播完的项目。所有媒体都在本地播完但整章未确认时，仍可能重播。

用 `xxt status --json` 或 `xxt report --json` 对照以下字段，时间单位均为秒。

| 字段 | 含义 |
|---|---|
| `checkpoint` | 最近保留的未播完断点。先核对 `courseId` 和 `chapterId`，它可能属于之前的章节。 |
| `report` 的 `checkpoints[]` | 队列中保留的各条媒体断点，`ended` 只表示本地播到结尾。不同来源可能时长相同，不按时长合并。 |
| `waitingForHuman` | 当前任务是否停在人工步骤。`requiresHuman` 也包含之前章节遗留的人工待办，可能在正常播放时为真。 |
| `media.seekable` | 浏览器当前可定位的秒数区间，形如 `[[0,120]]`。空数组表示此刻没有可用区间，旧进程没有该字段。网页还可能单独限制拖动。 |
| `media.currentTime` | 当前播放器的位置。播放器回退时，这个值可能小于 `checkpoint.currentTime`。 |
| `mediaResume` | 本地续播的首次有效播放采样。`target` 是目标位置，`observed` 是实播位置。切换课程或进入章节时清空。 |

`mediaResume.state` 为 `resumed` 表示采样已达到目标，为 `fallback` 表示采样低于目标。回退时程序从页面当前位置继续播放，保留较远的本地断点。`mediaResume` 为 `null` 时尚无本地续播采样，平台自行恢复时也可能如此。要确认播放仍在推进，请间隔一段时间再次查看 `media.currentTime`。

`mediaResume.reason` 区分断点超出当前范围（`outside-range`）、播放器拒绝赋值（`rejected`）、定位后回退（`reset`）、定位达到目标（`applied`）和未尝试（`not-attempted`）。仅在正常续播时观察结果，不拖动进度条测试权限。未播完的播放器消失或被替换时，最多等待 3 秒，仍未恢复则按重连预算重新检查该章。已保存的断点会保留，章节完成以平台目录为准。

### 故障恢复与心跳

内嵌页面在读取中切换时，先重新获取页面。持续异常、临时断网、播放卡顿或浏览器崩溃时，重建浏览器并重读目录。每章独立计数，目录读取另计。重试间隔从 1 秒开始翻倍，最长 8 秒。单章重试耗尽后记录失败并继续其他可处理章节。登录失效和验证单独处理。工作进程每 5 秒更新 `heartbeatAt`，包括暂停和等待人工期间。`status` 和 `report` 返回 `heartbeatAgeMs`，进程仍在且心跳超过 20 秒时 `stale=true`。进程已退出且任务残留 PID 时显示 `interrupted`。

`xxt retry --plan --json` 预览原队列可重试章节。加 `--failed` 限失败章，加 `--media` 限可重试媒体，两者互斥。核实 `sourceRun`、`targets` 和 `count` 后，账号空闲时按需执行 `xxt retry --failed --background --json` 或 `xxt retry --media --background --json`。按章去重，保留原队列其他章节记录，按仅播放模式运行。零标记、考试、外链、验证及登录阻塞不自动补跑。

`xxt status` 显示最近一次任务快照。目录叶章节统计与平台任务点计数可能不同。查询成功退出码为 0，任务结果看 `state`，完整退出码表见 [SKILL.md](SKILL.md)。登录过期后使用同一账号 `xxt login` 再 `xxt resume`。同一别名下登录另一身份会清除该别名的队列和课程缓存。

## P6.5 真实环境验收

**部分通过。** 在大学英语 `2.1.3 Pre-reading Activities` 的 234.51 秒音频上，新进程能恢复原课程和章节。测试中先让浏览器上下文离线，再主动关闭重建后的浏览器，工作进程两次都能自动重连。测试结束时章节完成数仍为 1/267。

该播放器曾定位到 10.328 秒，随即回到 0。修复断点覆盖问题后再次测试，程序保留了 3.082 秒的目标断点，首次实播采样为 0.459 秒，正确报告 `fallback`。**这门课的音频跨进程精确续播仍未通过。** 此结果仅覆盖该播放器。同期离线回归 47 项全部通过。

## 本地数据

每个账号按登录身份在 `workspace/<身份摘要>/learning.db` 建立 SQLite 索引，创建权限为 `0600`。十张表保存课程、章节、任务、断点、运行记录、草稿、事件、错误、认领信息和测验阶段。`scan.json` 记录本次扫描进度。`tasks.json` 继续负责当前进程的控制和恢复。旧版进程运行时不会热更新，结束后首次以可写方式访问索引会按运行 ID 导入可用的旧队列、章节和断点，保留原文件。历史题目和答案文件仍可用，未采集的内容需另行扫描。

`logout` 清除会话、凭据、当前队列和课程缓存，保留工作区、数据库、下载内容和草稿。工作区含个人学习记录，切勿公开分发。

默认目录 `~/.xxt/`，可通过 `XXT_HOME` 设置独立目录。`session.json` 包含登录凭据，`courses.json` 和 `tasks.json` 包含课程链接，均须保密。`run.log` 记录章节与操作信息，退出后仍保留。原始脚本放在 `legacy/`，可能含历史账号信息，禁止随项目公开分发。运行时不会载入这些脚本。

`config.json` 支持页面超时 `timeoutMs`、播放卡顿阈值 `stallMs`、单章或目录的重试上限 `retries`、回查前等待 `settleMs`，默认分别为 30000、60000、2、5000。时间单位为毫秒。

每个账号可在配置中设置 `logMaxBytes`（默认 5242880，范围 1024 至 104857600）和 `logBackups`（默认 3，范围 0 至 10）。写入将超限时轮转，`run.log.1` 是最近的备份。设为 0 时下次轮转清除备份。`logs --tail` 跨文件按时间顺序读取，遇到历史超长行可能少于请求行数。

`npm test` 使用隔离的浏览器页面和模拟账号。实际学校登录跳转、课程卡片和播放器可能因平台版本而异。首次使用建议先核对 `xxt list` 和一门课程的章节进度。

P9 真实联调覆盖密码登录、恢复会话、在线身份检查、课程列表和多题作业详情。上传、暂存和提交只在隔离页面验证。上传结果按文件核对，暂存需要新的成功回执，提交需在新页面回读状态。旧提示、透明文字、题干中的示例和按钮消失都不足以确认成功。
