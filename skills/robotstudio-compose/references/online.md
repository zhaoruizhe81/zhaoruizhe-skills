# 在线视觉跟随、动态避障与故障恢复

在 [v4 闭环工程](coupled.md)的 `servo` 下增加 `online`，可让两轴或三轴正交滑台在每个物理步重新计算参考。省略此项沿用[原伺服](servo.md)。`Loop.step(state, targets)` 只向电机发力，位置、速度、接触和工件位姿由刚体积分得到。控制程序与物理时钟在绕行和恢复期间继续推进。用实测位置开关和有超时的 `wait` 给到位留出时间。

## 可复现实验

在仓库根目录运行，使用[平台环境](platform.md)，每次选新目录。以下实测使用 Python 3.14.10、NumPy 2.5.5 和 MuJoCo 3.17.0。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B scripts/rsq.py coupled examples/online/crossing.json --out crossing-run
python3 -B scripts/rsq.py audit-coupled examples/online/crossing.json crossing-run
python3 -B scripts/rsq.py coupled examples/online/follow.json --out follow-run
python3 -B scripts/rsq.py audit-coupled examples/online/follow.json follow-run
PYTHONPATH=scripts python3 -B examples/online/probe.py variants
python3 -B scripts/rsq.py coupled variants/straight.json --out straight-run
python3 -B scripts/rsq.py audit-coupled variants/straight.json straight-run
python3 -B -m unittest discover -s tests -p 'test_online*.py' -v
```

[横穿试验](../examples/online/crossing.json)中，程序沿 X 轴直行 300 mm。半径 13 mm 的圆柱负载从 `[0.148,0.04,0]` m 静止出发，受世界 Y 方向 −0.36 m/s² 的重力加速横穿。半径 9 mm 的工具随滑台移动。固定相机每毫秒采样，延迟两拍。第 180 至 191 拍，横像素读数偏移 36 px，设备仍报有效。伺服在 0.182 s 检出 `vision_jump`，连续三拍重新通过检查后于 0.196 s 恢复。0.367 s 预测直达会侵入保护距离，开始横移。0.487 s 暂无可行速度，0.490 s 恢复绕行，0.557 s 恢复直达。

[跟随试验](../examples/online/follow.json)的基座绕 Z 轴旋转 0.22 rad。控制器仅执行 0.6 s 的 `delay`，三个原始轴目标始终为零。滑台追踪自由负载上方 60 mm 的位置。外层 `at` 独立给定期末位置，专项测试另用每步实测负载和工具世界坐标复算末 100 步相对误差。

| 工况 | 物理步数 | 实测结论 |
| --- | ---: | --- |
| `crossing` | 1160 | 横移范围 −4.77 至 +10.24 mm。工具中心到圆柱中心的平面距离减两半径之和，步末最小值 8.52 mm。全程相对下发参考的最大位置误差 0.872 mm 以内。 |
| `reverse` | 1160 | 反转负载初始 Y 和重力 Y，横移范围 −10.76 至 +4.60 mm，最小采样净隙 8.51 mm。 |
| `follow` | 600 | 三轴实测跨度分别为 93.32、47.95、18.03 mm。末 100 步的最大相对误差为 0.034 mm，末步约 0.013 mm。 |
| `straight` | 403 | 仅移除避障规划，扫掠在 0.40275 s 检出 `Cross` 与 `Part` 禁触。 |
| `persistent` | 217 | 未自报故障的偏移持续 60 拍。保持 35 步后 `recovery_timeout`，未再积分。 |
| `weak` | 42 | 纵轴电机降到 0.001 N，实测跟不上参考，`tracking_error` 恢复超时。 |
| `blocked` | 602 | 静止圆柱挡住通道，横轴限于 ±5 mm，`no_progress` 恢复超时。 |
| `early` | 940 | 删除到位等待和末尾延时，逐步跟踪通过但尚差 47.75 mm，判 `online_incomplete`。 |
| `idle` | 600 | 移除三维跟随，实测末位偏差 101.50 mm，`at` 失败。 |

[probe.py](../examples/online/probe.py) 生成表中七个变体的输入。在上面的 `straight` 命令中替换变体名即可逐项运行和复验。前三个正例的两次退出码都为 0，余下反例均为 1。`reproduced=true` 表示重放得到相同结论。连续碰撞另看 `sweep`，表中采样净隙只取离散步末值。

该脚本还从相同初态单独运行三组外力试验。它在取得步末状态后才给下一步设置外力，伺服拿不到施力表。`positive.jsonl` 和 `negative.jsonl` 中第 290 至 309 步对静止负载分别施加 ±0.126 N。0.291 s 负载位姿开始不同，0.293 s 前所有命令完全一致，延迟读数到达后估计分离，0.368 s 起两次 `corrected` 不同。实测横移分别达到 −16.47 和 +16.46 mm，最小采样净隙分别为 8.06 和 8.09 mm。`brake.jsonl` 在第 100 至 111 步对纵轴施加 −18 N，0.111 s 检出跟踪异常，0.125 s 恢复并到位。各行 `next_force` 作用于下一次积分。外力记录由脚本从头复跑并逐行比对，结果存入 `*-result.json`。这三组使用外部施力，标准 `audit-coupled` 仅用于上表的独立工程档案。

## 配置与命令证据

```json
{
  "online": {
    "tool":"Tip", "axes":["Rail","Cross"], "speed":0.32, "horizon":0.2,
    "tracking":0.0015, "tolerance":0.0004, "innovation":0.002, "confirm":3,
    "obstacles":{"Part":{"channels":["U","V","Depth"], "clearance":0.029, "max_speed":0.75}}
  },
  "recovery":{"steps":35, "attempts":2}
}
```

| 字段 | 含义 |
| --- | --- |
| `tool`、`axes` | 工具链正好包含所列的 2 或 3 个相互正交的移动轴，均为 `pid` 驱动，不能与 `corrections` 重复。轴顺序决定命令内向量的顺序。坐标变换来自工具和关节标定，允许旋转基座、固定安装偏移和非零 `home`。 |
| `speed`、`horizon` | 参考合速度上限，单位 m/s，至多为最慢的轴速上限。预测时长按秒计，从一个物理步到 10 s。 |
| `tracking`、`tolerance` | 上一步下发参考与当前实测位置允许的欧氏距离，以及结束时实测位置与最后有效目标的允许距离，单位 m。末步同时核对两项。 |
| `innovation`、`confirm` | 视觉预测残差上限，单位 m。故障后连续合格的步数默认为 3，允许 1 至 1000。确认期间仍占用 `recovery.steps`，第 `confirm` 个合格步恢复下发。 |
| `obstacles` | 最多 8 个具名障碍，`target` 为保留名。每项 `clearance` 给出工具中心和物体中心的最小距离，需含二者外形及所需余量。规划再加 `tracking` 作为跟踪余量。二维规划将物体投影到工作平面。 |
| `target` | 与障碍可同时使用，二者至少选一。配置 `channels`、`max_speed` 和世界系三维 `offset`，以视觉估计中心加偏移作为在线目标。未配置时沿用当步 `targets`。平面外偏差超过 `tolerance` 或轴目标越界会触发 `unreachable`。 |
| `channels`、`max_speed` | 每个物体绑定固定相机的 `u`、`v`、`depth` 三路必需视觉通道，目标几何、标定、量程和延迟须一致。`max_speed` 限制该物体的预测速度，单位 m/s，可取零表示静止。 |

`steps.jsonl` 每行的 `command` 来自上行状态，同行 `state` 是执行后的实测。`targets` 始终保存原参考，`corrected` 保存送入位置环的本步规划参考。`online.measured` 和 `start` 分别是步首实测与上步规划参考。`tracks` 记录传感器序号、采样时间、反投影位置 `xyz`、估计速度及补偿传输时间后的 `now`。估计器只使用有效标量和时间戳，排除诊断字段 `projection`、负载真值、未来输入和轨迹。速度用当前值与至多 12 个历史合格点中最早的一点作差，再按速度上限裁剪。

`online.goal` 给出当前目标，`path.direct` 给出预测时窗内最小裕量 `margin`、相对时刻 `at` 及障碍名。直达受阻后在二维搜索 48 个方向、三维搜索 144 个方向，每方向有全速和半速。对运动段和到点保持段分别求相对距离的最小值，裁到轴行程，筛去侵入保护距离和过度后退的候选，再按剩余距离、转向代价与裕量选择。`selected`、`velocity`、`travel` 和 `endpoint` 记录所选路径。每次只提交一个物理步。`mode=hold` 时仍可评估候选，实际锁住上次参考，防止把卡滞位置当成已完成的路径。原有 `tracking` 判据仍比较原参考，`motion` 包含相对 `corrected` 的逐步实测比较。

`sensors.*.faults` 新增 `{"kind":"offset","start":180,"steps":12,"value":36}`，对已经采得的标量加偏移，沿用其原有效状态和延迟。`sensor_*` 表示自报故障、过期、遮挡等无效样本。`vision_bounds` 表示反投影读数越界。`vision_jump` 表示预测残差超过 `innovation`，或位移超过 `innovation + max_speed × 采样间隔`。异常点不进入估计历史。`tracking_error` 恢复时须把跟踪误差降到门限的一半。`blocked` 表示未找到可行候选。持续绕行一个预测时窗后，若实测净位移低于 `speed × horizon × 0.1`，触发 `no_progress`。`events` 记录诊断、恢复、规划切换与锁停，`stop.json` 保存未积分的零命令。触发新故障会重置连续合格计数，恢复尝试总数和保持步数沿用 `servo.recovery`。

这些试验验证仿真时钟上的因果反馈。相机仅模拟已知几何中心的可见投影，限速匀速外推与有限方向搜索可能遗漏可行路径。开机即有的固定偏差或缓慢漂移可能骗过残差检测，测试中将纵像素固定偏置 60 px 后实际碰撞。完整刚体模型、扫掠和独立末位判据仍需保留。试验未验证真机感知、实时调度期限或制动距离。
