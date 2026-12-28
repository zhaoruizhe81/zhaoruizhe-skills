# 双臂并行搬运与等待环复验

[双臂示例](../examples/platform/parallel.json)用两台 SCARA 同时抬起零件 `part` 和空托盘 `tray`。左臂将零件放到中转台，撤离并释放互斥区。右臂把空托盘放入相邻槽位，夹取同一零件运到出料台。两臂共用 `handover`，通过 `ready` 和 `collected` 确认交接。

## 运行与核对

在仓库根目录按[平台指南](platform.md)准备环境。每条 `run` 命令使用新目录，`audit` 可复验运行目录或其中的 `project.zip`。

```sh
python3 -B scripts/rsq.py run examples/platform/parallel.json --backend kinematic --out parallel-k
python3 -B scripts/rsq.py audit examples/platform/parallel.json parallel-k --backend kinematic
python3 -B scripts/rsq.py audit examples/platform/parallel.json parallel-k/project.zip --backend kinematic
python3 -B scripts/rsq.py run examples/platform/parallel.json --backend mujoco --out parallel-m
python3 -B scripts/rsq.py audit examples/platform/parallel.json parallel-m --backend mujoco
python3 -B scripts/rsq.py audit examples/platform/parallel.json parallel-m/project.zip --backend mujoco
```

原示例 `dt=0.05` 秒，两后端各记录 336 帧，总时长 16.75 秒。可按下表对照 `pass-0/trace.json` 的 `frames` 和 `events`。

| 时刻（秒） | 可核对的事实 |
| --- | --- |
| 0.05 | `left.held=part`、`right.held=tray`。两个工件的中心分别跟随各自的 TCP。 |
| 0.65 → 0.70 | `feed/3` 和 `receive/3` 同时申请中转台。`locks.handover` 归 `feed`。 |
| 3.85 | 左臂释放零件，右臂仍持有托盘。双臂同时持件共 3.80 秒。 |
| 6.75 → 6.80 | `feed/8` 释放中转台，下一周期 `receive/3` 取得资源。 |
| 14.15 → 14.20 | `receive/11` 发出 `collected`，下一周期 `feed/9` 完成等待。 |
| 16.75 | 零件中心位于 `[4.5, 2.7, 0.5]`，托盘中心位于 `[3, 1.5, 0.5]`。两夹具和互斥区均已释放。 |

`overlap` 统计两项任务同时执行有效动作的时长，排除 `delay`、`acquire` 和 `wait`。本例为 0.65 秒。`metrics.parallel_seconds` 按实际持件状态累计，在等待中继续夹持的时间也计入。`metrics.peak_held` 是同时持件的机器人数量峰值，`metrics.contested_grants` 是多个申请者同拍争取空闲资源的授予次数。本例分别为 2 和 1。

## 等待、仲裁和交接

每台设备分配给一个任务。协调任务可省略 `robot`。动作在周期开始时读上一帧，周期末提交结果。`wait` 在首次读到目标值时完成。`acquire` 按任务名字典序分配空闲资源，已有持有者时排队。即使本拍执行 `free`，其他任务也要等到下一拍。交换任务的 JSON 声明顺序不会改变获胜者。该规则没有先到先得保证。

一台夹具同时最多持有一件物料，一个工件同时最多归一台夹具。取件要求 TCP 距物料中心不超过 1 mm。工件在 `release` 的提交帧解除夹持，此拍仍禁止另一台设备接手。把工件放稳、原夹具撤离、确认交接条件后再让另一台设备靠近。共享区域应由规划显式声明，执行器不会从几何自动生成互斥区。

每拍只为正在阻塞的 `acquire` 和 `wait` 建立等待关系。资源申请者指向当前持有者或同刻胜者。信号等待者指向唯一写入任务中尚能写出目标值的下一步 `set` 或 `sample`。传感器采样前两种结果均有可能。没有后续有效写入或写入被 `--block` 屏蔽时，`owner` 为 `null`。延迟启动、移动、普通延时或准备解锁的任务没有等待出边。

闭合等待环在首次出现的周期末报告 `deadlock`。自等待也可成环。若同拍存在多个环，选择环内任务名最小者所在的环，从该任务沿依赖方向列出 `failure.cycle`。排在环外的等待者只进入等待记录。无环时，局部超时记为 `wait_timeout`，先触及全局时限记为 `deadline`，当拍仍在阻塞的关系列入 `dependencies`。同拍发现协作冲突、环路和局部超时时，按此顺序报告首错。

## 证据与反例

出现同时持件、同拍争夺空闲资源或协作故障时，`trace.json` 和 `verdict.json` 增加 `coordination`。普通单件交接沿用原始帧和事件。三个列表分别记录以下信息。

| 列表 | 字段含义 |
| --- | --- |
| `parallel` | `holders` 将机器人映射到所持工件。区间从 `start` 起到 `end` 前为止，持有者或工件变化时拆段。三台同时持件仍只计一段时间。 |
| `arbitration` | 每次授予的时刻 `t`、资源 `resource`、胜者 `owner`、获准动作 `step` 以及按任务名排列的申请动作 `contenders`。 |
| `waits` | 每段关系记录 `waiter/robot/step/op`、`owner/owner_robot/owner_step/owner_op` 和 `target`。`since` 是本动作开始时刻，`start` 是当前阻塞关系开始时刻，`t` 是该段最后一个阻塞周期的末时刻，`elapsed` 从 `since` 累计。换持有者时另起一段。 |

`audit` 从原始事件和上一帧的锁、信号及夹持状态复算首个允许完成的周期，逐帧检查持件身份和物料中心，再核对并发、仲裁与等待记录。对协作失败，复验保留尚未完成的动作，按入度逐步剔除环外任务，独立核对首错时刻和闭环。归档复验还会从原规划重跑各轮。复现出的失败仍返回 1，`reproduced=true`，失败目录没有交付 ZIP。

```sh
python3 -B scripts/rsq.py simulate examples/platform/parallel.json --block collected
python3 -B -m unittest discover -s tests -p test_coordination.py -v
```

屏蔽 `collected` 后，`feed/9` 从 6.75 秒等到 21.75 秒，返回 `wait_timeout`。另可在副本里交换 `feed` 最后两步，让左臂持锁等待右臂确认。6.75 秒时 `feed/8` 等待 `receive/11` 发信号，`receive/3` 等待 `feed/3` 取得的资源，形成混合环。若把 `receive/1` 的工件换成 `part`，0.05 秒即报 `occupied`，持有者为 `feed/1`。空夹具或夹错件释放报 `release_empty`，取件位置超差报 `grip_miss`，结束仍持件报 `unfinished`。

本例在 MuJoCo 3.17.0 下复算 1,998 个积分子步，接触列表为空。结果限于[已建模的几何和给定运动](mujoco.md)，未检验工件碰撞、夹持力、滑移、全部连杆互碰或原生 RobotStudio 控制器时序。
