# Windows 运行与排错

## 运行目录

在技能根目录用 `python3 -B scripts/rsq.py build plan.json --out first` 创建运行目录。Windows 本地可追加 `--install 'E:/Tools/RobotStudio6.08'`，跨机则传整个新目录，核对规划、`Recipe.cs`、加载项源码和候选包的 SHA-256。在交互桌面的 PowerShell 中按阶段运行，以下路径仅作示例。

```powershell
$root = 'E:/Tools/RobotStudio6.08'
& './first/run.ps1' -Install $root -Doctor
& './first/run.ps1' -Install $root
```

`-Doctor` 输出主机、版本、RobotWare 分发包、缺失库件和桌面标志。要求 `desktop=true`，确认 x64 软件可用。导入能力、创建虚拟控制器和编译能力以建站日志为准。脚本用本机 .NET Framework 编译器编译加载项，依赖 6.08 随软件安装的组件。复用代码时保留这套版本目录。

首次运行使用空站。在 `build.log` 确认装配、逆解、控制器映射和两个阶段的结果。只对确认由本次代码构建的 `SprayPalletProcess` 在组件验证提示中允许本次执行，保留默认信任设置。正常完成有 `Recorded first`、`first.json` 和原生渲染 `first.png`。取出 `Output/<时间戳>/<name>.rspag`，不要打包运行目录。

执行 `rsq reopen plan.json candidate.rspag --out replay` 后，把这个全新目录送到目标桌面。先结束本次建站会话，保留其他程序，再运行 `& './replay/run.ps1' -Install $root`。复开目录只编译观察加载项，使用包内组件、控制器备份和信号。检查 `Recorded reopened`、`reopened.json` 和 `reopened.png`。`Recorded` 表示记录已发布，仍需检查 `complete`、首个失败点以及 `diff` 和 `package` 的结果。

`stage.json` 在生成时确定运行模式、UUID、规划、候选包及组件指纹。缺包、换包、复开夹带本地工艺 DLL 或复用输出路径时另建目录，保留失败现场。两轮分别保存 `build.log`、`<mode>.manifest.json` 和 `<mode>.json`。清单把轨迹、日志、进程启动时间、工作目录、实际版本和解包目标关联起来。手工合并或只复制两份轨迹会丢失交付证据。全流程命令及目录结构见 [分阶段运行](pipeline.md)。

## 如何定位失败

| 现象 | 下一步 |
| --- | --- |
| 仅出现 `Add-in loaded` | 核实是目标实例、空站已激活，查看是否有待处理的应用对话框。 |
| 库件或射线校验失败 | 对照 `libraries.txt`、ABB Library、模型方向、包围盒顶面和 `surface`，不能把护栏顶当滚筒。 |
| 逆解或 RAPID 失败 | 找日志里首个失败点，核对基座变换、法兰 TCP、接近高度、目标和对应任务的编译记录。 |
| 重开后 50366、任务停在首个 MoveAbsJ | 留存事件窗、程序指针和最后一帧，核对恢复的系统及任务状态。观察器等待连续就绪 12 秒再启动。这一措施在本次复测有效，尚未证实是全部 50366 的原因。 |
| 计数停滞 | 先看 `first_unmet` 对应工件的 `signals`、`tasks`，对照 `inspect` 的 `wires` 与备份 EIO。一个控制器在等另一个时先看上游。 |
| 视口空白 | 对照原生截图、记录和实际实时视口，分别说明能否正常显示和能否完成仿真。 |

## 证据边界

观察器约每 25 ms 墙钟轮询。信号变化或距上次记录至少 150 ms 仿真时间时采一帧。信号变化或距上次任务读取至少 500 ms 时刷新任务状态，`task_ms` 单列实际读取时刻。仿真间隔大于 500 ms 时按证据缺失处理。每次观察最多 12000 帧，墙钟上限为 `min(1800, 120 + 90 × 件数)` 秒。超时检查日志及 `complete=false` 的记录。长批次建议独占一轮仿真，避免多个虚拟站争抢资源。

起止检查法兰安装，轨迹检查吸具原点相对 TCP 的距离不超过 5 mm。吸附随动允许 30 mm 采样偏差，释放后按 `release.mm` 和 `release.deg` 验收。末帧按实测工件姿态逆变换到托盘坐标系。复开必须更换运行 UUID 且有独立轨迹，规划、包和采样记录各有指纹。指纹用于检查错配，不用于证明未知组件的来源。

`watch` 在常规记录之外订阅 `Simulator.Tick`，按规划核对采样间隔、相邻关节角差和指定对象对。常规记录中的每台机器人六轴角度还须与同一时刻或相邻 Tick 的整组六轴角度一致。样本之间、未选对象、实体设备和涂层质量仍待另验。STEP 工件先核对模型原点，首跑及重开前再核对工件尺寸和实际顶面中心，允许 0.1 mm 误差。

`selfcheck --native DIR` 从 `DIR/{single,dual,variant}` 读取 `<name>.rspag`、`first.json` 和 `reopened.json`。新版采集另用 `RSQ_TEST_INTEGRATION` 指定 [实测记录](../TEST-RECORDS.md) 中的证据根目录。两者均复判已有文件，另跑虚拟站需走建站与复开流程。
