# xxt-automation

Agent 调用约定见 [SKILL.md](SKILL.md)。使用 `xxt start 1 --background --json` 启动后台进程，使用 `xxt status --json` 查询，`xxt report --json` 获取章节明细，`xxt logs --tail 20 --json` 查看日志。后台启动会等待会话锁和首次任务写入，浏览器仍需要图形桌面。终端无需交互。

Node.js 22 及以上版本，使用 Playwright 控制可见的 Chromium 浏览器。首次安装使用 `npm ci`、`npx playwright install chromium`、`npm link`。不做全局链接时可用 `node bin/xxt.js` 替代 `xxt`。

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

## 作业、实验和附件

```sh
xxt works 1,3 --pending --json
xxt works --all --json
xxt work 1 12345 --json
xxt work 1 12345 --question 2 --file ./报告.pdf ./源码.zip --json
xxt work 1 12345 --question 2 --existing 报告.pdf 源码.zip --submit 12345 --json
```

示例中的 `12345` 是 `courses[].works[].id`。每次重新查询在线课程，确认课程名、班级和作业 ID。同一账号的播放任务占用会话时需先结束该任务。`works` 只扫描列表和章节。`--pending` 包括未交和待重做等状态，可能包含已经截止的作业。`works[].lab` 按作业标题识别，`labs` 按章节名中的实验、实训、上机、实践报告、实操筛选，保留章节完成标记。它们是候选项，未覆盖独立实验平台。`labs=null` 表示目录读取失败。

`work` 默认查看题干、作答时间、图片数量、可识别的参考附件名和逐题附件入口。`preview` 和 `view` 仅供查看。`dowork` 会打开作答页，限时任务需先核对平台规则。`--file` 在指定题目上传并暂存，多题必须指定题号。单个文件上限 500 MB。`--existing` 对照该题已暂存的全部附件名，名称一致不代表内容一致。`--submit` 后重复作业 ID 会正式提交**整份作业**，可与 `--existing` 或 `--file` 二选一使用。未见确认回执时返回 4，先在网页核对，避免重复上传或提交。

### 截止时间、文件要求和素材

`todo` 和 `works` 默认在打开作业列表、作业详情和章节目录这几次主要导航之间至少间隔 5 秒。用 `--interval 10` 可调为 10 秒，接受 2 至 300 秒整数。间隔只控制扫描导航，页面自身的资源加载和翻页仍由浏览器处理。下载文件存放在作业目录的 `materials/` 中，单文件上限 64 MiB。

`todo` 每扫完一门课更新 `progress.json`。默认遇验证返回 4，查看 `verification.type`。加 `--wait-verification` 可在可见窗口等待本人操作最多 5 分钟，期间只检查页面变化。验证消失后重新读取当前课程一次。再次遇验证时停止。等待提示写入 stderr，stdout 仍只输出最终 JSON。

```sh
xxt todo --interval 10 --wait-verification --json
xxt todo --resume --interval 10 --wait-verification --json
```

第二条用于恢复中断扫描。请保留原账号、相同选课范围和 `--details` 设置。若课程标识或顺序变化，恢复会停止。已扫描的课程沿用上次快照，重新扫描时去掉 `--resume`。只有 `todo` 支持断点恢复。上传和提交不参与自动重试。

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

音视频按正常速度播放。若浏览器要求用户手势，请在原网页点击播放。文档使用网页阅读、翻页控件，作业、测验和验证由本人操作，处理完执行 `xxt resume`。验证后重新检测当前页面。文档或作业处理后返回目录核对，平台尚未确认的章节保留待处理状态。

### 如何判断是否续播成功

新进程恢复时重新扫描原队列，跳过平台确认完成的章节。平台已有播放位置优先。只有课程、章节、媒体标识和时长匹配，且播放器从零开始并允许定位时，才尝试使用本地断点。媒体地址变化可能导致匹配失败。

用 `xxt status --json` 或 `xxt report --json` 对照以下字段，时间单位均为秒。

| 字段 | 含义 |
|---|---|
| `checkpoint` | 最近保留的未播完断点。先核对 `courseId` 和 `chapterId`，它可能属于之前的章节。 |
| `media.currentTime` | 当前播放器的位置。播放器回退时，这个值可能小于 `checkpoint.currentTime`。 |
| `mediaResume` | 本地续播的首次有效播放采样。`target` 是目标位置，`observed` 是实播位置。切换课程或进入章节时清空。 |

`mediaResume.state` 为 `resumed` 表示采样已达到目标，为 `fallback` 表示采样低于目标。回退时程序从页面当前位置继续播放，保留较远的本地断点。`mediaResume` 为 `null` 时尚无本地续播采样，平台自行恢复时也可能如此。要确认播放仍在推进，请间隔一段时间再次查看 `media.currentTime`。

### 故障恢复与心跳

任务运行中遇到临时断网、播放卡顿或浏览器崩溃时，按课程重建浏览器并重读目录。重试间隔从 1 秒开始翻倍，最长 8 秒。登录失效、验证和页面结构异常需单独处理。工作进程每 5 秒更新 `heartbeatAt`，包括暂停和等待人工期间。`status` 和 `report` 返回 `heartbeatAgeMs`，进程仍在且心跳超过 20 秒时 `stale=true`。进程已退出且任务残留 PID 时显示 `interrupted`。

`xxt status` 显示最近一次任务快照。目录叶章节统计与平台任务点计数可能不同。查询成功退出码为 0，任务结果看 `state`，完整退出码表见 [SKILL.md](SKILL.md)。登录过期后使用同一账号 `xxt login` 再 `xxt resume`。同一别名下登录另一身份会清除该别名的队列和课程缓存。

## P6.5 真实环境验收

**部分通过。** 在大学英语 `2.1.3 Pre-reading Activities` 的 234.51 秒音频上，新进程能恢复原课程和章节。测试中先让浏览器上下文离线，再主动关闭重建后的浏览器，工作进程两次都能自动重连。测试结束时章节完成数仍为 1/267。

该播放器曾定位到 10.328 秒，随即回到 0。修复断点覆盖问题后再次测试，程序保留了 3.082 秒的目标断点，首次实播采样为 0.459 秒，正确报告 `fallback`。**这门课的音频跨进程精确续播仍未通过。** 此结果仅覆盖该播放器。同期离线回归 47 项全部通过。

## 本地数据

默认目录 `~/.xxt/`，可通过 `XXT_HOME` 设置独立目录。`session.json` 包含登录凭据，`courses.json` 和 `tasks.json` 包含课程链接，均须保密。`run.log` 记录章节与操作信息，退出后仍保留。原始脚本放在 `legacy/`，可能含历史账号信息，禁止随项目公开分发。运行时不会载入这些脚本。

`config.json` 支持页面超时 `timeoutMs`、播放卡顿阈值 `stallMs`、每门课的重试上限 `retries`、回查前等待 `settleMs`，默认分别为 30000、60000、2、5000。时间单位为毫秒。

每个账号可在配置中设置 `logMaxBytes`（默认 5242880，范围 1024 至 104857600）和 `logBackups`（默认 3，范围 0 至 10）。写入将超限时轮转，`run.log.1` 是最近的备份。设为 0 时下次轮转清除备份。`logs --tail` 跨文件按时间顺序读取，遇到历史超长行可能少于请求行数。

`npm test` 使用隔离的浏览器页面和模拟账号。实际学校登录跳转、课程卡片和播放器可能因平台版本而异。首次使用建议先核对 `xxt list` 和一门课程的章节进度。

P9 真实联调覆盖密码登录、恢复会话、在线身份检查、课程列表和多题作业详情。上传、暂存和提交只在隔离页面验证。上传结果按文件核对，暂存需要新的成功回执，提交需明确成功并在新页面回读状态。旧提示、透明文字、题干中的示例和按钮消失都不足以确认成功。
