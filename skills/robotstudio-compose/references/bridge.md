# 一份搬运规划，两种后端

`bridge` 读取 `version=2` 的工件、机构、任务和判据，同步生成 RobotStudio 6.08 规划。用它核对同一搬运任务在通用仿真及真实虚拟控制器中的落位和节拍。通用仿真与六轴机械臂可有不同的关节构型和耗时。

## 运行与验收

```sh
plan=examples/platform/handoff.json
binding=examples/platform/handoff-abb.json
rsq bridge "$plan" "$binding" --backend mujoco --out trial
rsq bridge "$plan" "$binding" --backend mujoco --out checked --evidence records
```

从技能根目录运行，依赖见[通用项目](platform.md)。默认通用后端是 `kinematic`。第一条命令生成 `platform/project.zip`、`mapping.json`、`native.json`、`native/first/` 和 `bridge.json`。前两步先检查映射和通用仿真，通用任务未通过就停止。原生建站前还需通过[预检](preflight.md)。此时 `staged` 表示可进入原生首跑。

Windows 交互桌面上可在首次运行时加 `--install E:/Tools/RobotStudio6.08`。跨机时用 `trial/native/first` 建站，再按[原生运行说明](run.md)使用 `trial/native.json` 和原包在新进程中独立复开。将同一包、首跑和复开证据按[目录约定](pipeline.md)放入 `records`，使用原始输入和新的 `checked` 目录执行第二条命令。

检查 `bridge.json` 的 `delivered` 以及 `checks`。每轮先核对完成数、各次释放台面顺序和总时限，再按原始 `checks` 分别计算工件中心偏差、夹持和释放次数、仿真时长。单件原生验收要求每次释放前存在唯一一次有效吸附，计数按这些完整的吸放对核对。原生两轮以及通用工程均通过时，结果包含 `platform/project.zip` 和 `native/delivery.zip` 的 SHA-256。单独的子工程通过仍可能因跨后端判据不符而失败。复验需保留原题、设备绑定和原生采集，不能用摘要替代采集。

## 映射范围

- [通用规划](../examples/platform/handoff.json) 用一个固定 `arm` 或 `gantry`、一个从零开始的任务、一个轴对齐的箱形工件。台面用静态 `fixture`，其余障碍物用固定实心箱体。工件从支承面取走，可依次放到不同中转台再取走。最终 `placed.at` 应为工件落在目标台中心时的世界坐标。
- [设备绑定](../examples/platform/handoff-abb.json) 只指定站名、控制器名、已校准的机械臂资产、基座底部世界高度、简化吸具尺寸和撤离高度。设备位置和偏航取自通用世界系。`tool_mm` 的第三项也是吸具 TCP 高度，`clear_mm` 为世界坐标，单位毫米。
- 位置从米换算到毫米，偏航从弧度换算为度。工件与台面的中心加各自半高得到顶面。每个搬运点也沿世界 Z 加半件高，原生 TCP 固定朝下。复判时从实测释放点减去半件高。`mapping.steps` 记录每个展开步骤的来源、原生动作和对应点位。
- 初始 TCP 点采用 `MoveAbsJ`，随后 `move` 和 `path` 按原速度逐点转为 `MoveL`。速度和延时必须能精确表示为整数毫米每秒及毫秒。`grip`、`release` 映射为真空控制。通用规划可显式加入稳定等待，示例在取放前各等待 200 ms。控制器另有就绪、完成和复位握手。
- 要求一个 `placed`，可附 `duration` 与 `count` 的 `grip`、`release`。原生总时限取规划时限和有效时长上限的较小值，角误差上限 2°。可达性、原生接触和随动另验。未映射的判据、导航、曲线加工、外部信号、资源、并发或策略均在生成前报错。

`judge` 针对通用工程按[原题要求](requirements.md)复验。跨后端当前复算上列通用规划判据，题面中额外的机械、工艺与部署要求仍需单列证据。
