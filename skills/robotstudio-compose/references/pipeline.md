# 分阶段运行与复验

在仓库根目录运行 `python3 -B scripts/rsq.py`，下文简写为 `rsq`。每次 `--out` 都用尚未创建的目录。命令同步执行，进度和终态写入该目录的 `run.json`。重试时保留旧目录，另选新路径。

```sh
rsq run examples/single.json --out prepare
rsq run examples/single.json --out review --evidence records
```

第一条只检查规划、推演任务并生成 `prepare/first/`。成功时 `ok=true`、`status=staged`、`delivered=false`，桌面预检和原生验收均待补证。在其他机器手工采集时按 [Windows 运行说明](run.md) 执行，保留两个独立运行目录。

首次建站先做[离线预检](preflight.md)。`run.json` 的 `stages.preflight.result` 保留报告。确定失败时退出 1，查看 `first_unmet`，不会生成 `first/` 或启动 PowerShell。通过后 `first/preflight.json` 与首跑脚本一起保存。使用 `--evidence` 时仅对原规划做结构、语义和联锁检查，运动结果来自实际两轮记录。

## 复验指定包

第二条只读取 `records/` 中的原始证据。包名取自规划的 `name`，单机样例如下。

```text
records/
  SingleMove.rspag
  first/
    stage.json
    launch.json
    first.json
    build.log
    first.manifest.json
  reopened/
    stage.json
    launch.json
    reopened.json
    build.log
    reopened.manifest.json
```

复验跳过生成和桌面启动。缺文件时 `status=pending`，在对应阶段的 `missing` 列出路径。程序不搜索其他候选包，不用旧的 `diff.json`、扁平目录下的轨迹或 `.tmp` 文件补齐证据。原始规划也要保留，改动文件字节会改变指纹。

证据齐全时，重新回读候选包，分别执行 `accept`，再对两份记录执行 `diff`。每轮都需要五份原始文件。`stage.json` 固定阶段、规划和运行标识，复开还固定候选包与包内组件指纹。`launch.json` 记录该轮 `stage.json` 的 SHA-256、运行标识、PID、阶段及进程启动时间。两份记录均需与清单和启动日志一致，清单中的轨迹与日志指纹须匹配原文件。任一轮单独缺少生成或启动记录都会阻断交付。截图供查看，不参与五份文件的核验。

首跑的六轴求解日志要与 RAPID 备份对应。使用 MultiMove 时，两轮实际任务映射都要符合规划。观察器的[程序指针](vc.md#程序指针与分支验收)需能对应活动模块、入口过程、查询时序及条件分支。两轮的工作目录、进程、运行标识和实测轨迹须独立，复开日志还需指向本轮解包的工作站及原包里的 `CellProcess.dll`。归档前后复核证据指纹和 ZIP 内的候选包，全部通过后才发布 `delivery.zip`。

## 只读复判历史记录

有采集清单的老记录若缺少生成或启动附件，可以显式查看其余证据。将报告放在证据目录外。

```sh
rsq accept examples/single.json records/SingleMove.rspag records/first/first.json --historical --report history-first.json
rsq diff examples/single.json records/SingleMove.rspag records/first/first.json records/reopened/reopened.json --historical --report history-diff.json
```

`historical=true` 表明本次结果仅供查阅。每轮的 `missing` 列出缺失的生成或启动附件，`pending` 保留未覆盖项。此开关只容许这两种文件缺失，已有附件冲突、日志或轨迹错误、程序指针不符仍会失败。更早的包若没有可回读的站级工艺指令，会自动标记 `legacy=true`，仅复查当时采集的项目。上述两种结果均不具备归档资格。

`package` 和 `run` 都重新严格验收，不接受 `--historical`。找回原始附件时，将其与对应的包、清单、日志、轨迹放入单独副本，核对运行标识和摘要后重新严格复判。缺失记录无法找回时，重新建站并独立复开。文件摘要可以发现错配，整套证据的来源还需要独立保管的原件或指纹来确认。

## 在 Windows 同步采集

```powershell
rsq run examples/single.json --out records --install 'E:/Tools/RobotStudio6.08' --timeout 1800
```

`--install` 与 `--evidence` 互斥。使用 Windows 交互桌面和已确认来源的组件。预检执行 `first/run.ps1 -Doctor`，查看 `first/doctor.log`。两轮启动输出分别保存在各自目录的 `launcher.log`，建站与播放日志为 `build.log`。

每轮等待加载项发布实际的 `<阶段>.manifest.json` 并读回。出现 `launch.json`、进度日志或单独的轨迹文件都不足以完成这一步。`--timeout` 为正数，单位秒，默认 1800。桌面预检单独计时，每轮启动和等待清单共用一份时限。关闭窗口后另等进程退出，最多取 30 秒与 `--timeout` 的较小值。

程序只根据本轮 `launch.json` 请求正常关闭。它核对运行标识、阶段和 `stage.json` 指纹，再核对该 PID 的启动时间、桌面会话、程序路径和加载项目录。身份冲突时停止。窗口拒绝关闭或未按时退出时，查看该轮 `close`、`reason` 和桌面提示，人工确认实例及未保存内容。程序不会按进程名批量关闭、强制结束进程或代点对话框。

首跑结束后，从 `first/Output/` 下本次生成的唯一时间戳目录取出同名包，核对指纹后留在输出根目录。首跑验收通过才在新建的 `reopened/` 中使用同一份候选包独立复开。完整采集目录也可直接作为后续 `--evidence` 输入。

## 读取结果

`stages` 中的 `preflight`、`generate`、`doctor`、`verify`、`first`、`reopened`、`diff`、`package` 分别记录离线预检、生成、桌面预检、原生包回读、首跑、独立复开、两轮复判和归档。每项状态为 `pass`、`fail`、`skipped` 或 `pending`。运行中 `current` 指向当前阶段，失败后 `failed` 指向出错阶段。

| 退出码 | 结论 |
| --- | --- |
| 0 | `staged` 表示预备完成。只有 `delivered=true` 且 `status=delivered` 才产出通过验收的 `delivery.zip`。 |
| 1 | 必需证据缺失或判据未通过。查 `missing`、`reason` 和 `result.first_unmet`。 |
| 2 | 输入或执行异常，包括目录已存在、规划无效、采集超时或进程身份核对异常。已创建目录时检查 `run.json`。 |

验收结论限于当前规划和采集覆盖的虚拟工况。普通 `watch` 只检查列出的对象对。启用[全站检测](line.md#全站几何复验)后还要核对每个仿真采样时刻的全站对象对。相邻采样之间的运动与实体设备仍需单独验证。
