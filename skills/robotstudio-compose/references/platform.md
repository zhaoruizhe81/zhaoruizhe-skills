# 用规划组装通用机器人仿真

`version=2` 接受任意任务名和设备名。算法按动作和机构分派。要求原生 ABB 包时走[原生规划](plan.md)。两种格式的单位、模型和交付物不同。

## 从目标到工程

从技能根目录执行。推荐单独的 Python 3.10+ 虚拟环境。只做规划检查需要 `jsonschema>=4.18`。完整运行还需要 NumPy、MuJoCo、Pillow、python-docx、带 libx264 的 FFmpeg、ffprobe 和[中文字体](video.md)。

```sh
python3 -m pip install -r requirements-platform.txt
python3 -B scripts/rsq.py discover --kind arm
python3 -B scripts/rsq.py discover arc
python3 -B scripts/rsq.py discover --schema --report registry.json
```

`registry.json` 的 `schema` 是完整 JSON Schema。单项发现返回必填字段、对象引用和支持的机构。用目标文件格式、需要测量的物理量和精度挑选后端。先写可观察的判据，再排动作。若某个量没有传感器或模型支持，列明待验证项，避免用动作计数推定工艺效果。

以下是一个最小的回转升降机构任务。终点用世界坐标，`move` 的目标相对工装。动作名、对象名与示例无绑定关系。

```json
{
  "version": 2,
  "title": "到达检测点",
  "frames": {"jig": {"pose": [2, 2, 0.4, 0]}},
  "scene": {"size": [4, 4]},
  "robots": {"probe": {"kind": "arm", "links": [0.7, 0.5], "pose": [1.5, 2, 0], "tcp": [2.2, 2.3, 0.8]}},
  "tasks": {"inspect": {"robot": "probe", "steps": [{"op": "move", "frame": "jig", "to": [0, 0, 0.1]}]}},
  "checks": [{"id": "tip", "kind": "position", "robot": "probe", "at": [2, 2, 0.5], "tolerance": 0.001}]
}
```

下文的 `rsq` 表示 `python3 -B scripts/rsq.py`。`--out` 和 `--report` 都使用新路径，报告放在证据目录外。

```sh
rsq lint plan.json
rsq compile plan.json --out model
rsq simulate plan.json --backend kinematic
rsq run plan.json --out run1 --backend mujoco --media --fps 12 --speed 2
rsq audit plan.json run1/project.zip --backend mujoco --report checked.json
```

`compile` 仅写入原始规划、坐标与任务展开结果和 MJCF。`simulate` 在内存推演。`run` 另建目录并按判据决定能否交付。`audit` 接受原始运行目录或工程压缩包。成功返回 0，判据失败返回 1，输入或执行错误返回 2。

## 对象与时钟

全部长度用米，时间用秒，角度用弧度。右手坐标系，Z 向上，偏航从 +X 朝 +Y 为正。ID 以英文字母开头，最多 48 位，可包含数字、下划线和连字符。

| 规划位置 | 物理含义 |
| --- | --- |
| `scene` | 地面从 `[0,0]` 延伸到 `size=[X,Y]`，`height` 默认 4。边界与障碍独立检查。 |
| `frames` | `pose=[x,y,z,yaw]` 相对 `parent`，默认 `world`。先旋转再平移，允许多级引用，禁止环。 |
| `scene.objects` | `pose` 为几何中心，`size=[长,宽,高]`。`box/wall/fixture/obstacle` 为可偏航箱体，`cylinder` 的前两尺寸为相等的直径。`motion=[[t,x,y],…]` 从 0 开始，时刻严格递增，按绝对时钟插值，首点须与 `pose` 一致。 |
| `item` | `scene.objects` 中 `kind=item` 的物料，以中心夹取并随末端移动。禁止独立运动和 `solid=true`，不模拟掉落、堆叠稳定性或载荷碰撞。 |
| `robots` | `pose=[x,y,yaw]`，`tcp=[x,y,z]` 与其共用 `frame`，基座坐标系在地面。`radius/height` 为底座包络，`reach` 为水平行程半径，`z_range` 为竖直行程，`speed` 为默认速度。 |
| `arm` | 两个绕 Z 轴的转动关节和竖直升降轴，`links=[L1,L2]`，固定肘形。检查内外半径和正解回代，直线按插值偏差增密。 |
| `gantry`、`mobile` | 前者为直角坐标末端，后者为差速底盘加直角坐标末端。导航时末端相对底盘固定。`wheelbase/wheel_radius/turn_rate` 定义轮距、轮半径、最大偏航速率。 |
| `surfaces` | `origin`、正交单位向量 `u/v`、二维 `size` 和局部矩形开口 `holes`。`u × v` 指向工具。表面是加工基准，物理墙体另建实体。 |
| `tasks` | 每项包含 `steps`，可选 `robot` 与 `start`。一个机器人只归一个任务。无设备任务可做定时和协调。`signals` 是布尔初值表，`resources` 是互斥区名称列表。 |

默认 `dt=0.1`、`timeout=180`、`seed=42`。仿真使用整数周期，启动时间向上对齐。每周期从上一帧读取，周期末一起提交。动作至少占一帧，延时向上取整。所有机器人共享时钟，列表顺序不会改变信号可见时刻。最多 32 台设备、64 个任务，每任务展开后最多 4096 步。总周期不超过 10 万，周期与设备数之积不超过 25 万。

## 动作与结果

| 动作 | 参数和效果 |
| --- | --- |
| `move`、`path`、`arc` | `to`、`points`、`via` 与 `to` 分别描述直线、折线、三点圆弧。可设 `frame`、`speed`，坐标为绝对点。圆弧弓高上限 0.5 mm。 |
| `navigate` | 仅移动底盘，`goal=[x,y,yaw]` 为世界位姿。`planner` 可选 `astar` 或 `dijkstra`。`resolution/margin/max_wait` 控制网格、余量和等待。建图输出与导航先验分开存放。 |
| `sample` | 读取当前底座前方单束距离、偏航和轮角，`distance` 默认 0.5。可把接近状态写入 `signal`。超量程无命中。 |
| `scan` | `surface` 引用作业面。`width/gap/overlap/speed/direction/cell` 控制喷幅、间距、搭接、速度、行向与复算网格。过孔关工具，开工具时检查遮挡。可设 `permit` 引用许可，已声明的 `SupplyEnabled` 也须为高，见[有效作业量](surface.md)。 |
| `grip`、`release` | `item` 必须唯一占用。取件误差至多 1 mm，释放后物料保持当前位置。结束时不得持件。 |
| `set`、`wait` | 指明 `signal` 与 `value`。每个信号只允许一个写入任务，等待需 `timeout`。仅仿真时可 `--block 信号名` 屏蔽写入，验证缺信号时的行为。 |
| `acquire`、`free` | 显式申请和释放 `resource`。同周期竞争按任务名字典序仲裁，释放后下一周期可取。申请可给 `timeout`。不会自动推导物理互斥区。 |
| `delay`、`repeat` | `seconds` 等待，`count` 次展开 `steps`。展开后按 `任务名/从1起的序号` 引用动作。 |

`checks` 中每项有唯一 `id` 和 `kind`。至少声明一项。位置和时序都用真实执行帧判定。

- `position`、`base`、`placed` 检查末端、底盘、物料中心终态。位置参数为 `at` 与 `tolerance`，底盘另给 `yaw_error`。`signal` 核对末态布尔值。
- `order` 要求 `before` 结束不晚于 `after` 开始。`overlap` 计算两个 `tasks` 同时执行的秒数，排除等待信号、申请资源和延时，要求达到 `minimum`。`count` 按 `op` 统计展开次数，可限定 `robot`，要求等于 `exact`。`duration` 限制 `maximum`。
- `navigation` 核对 `robot` 的最大定位误差 `max_error`，可限定累计 `max_distance` 和 `min_scans`。`coverage` 取同一作业面各次扫描中最低的覆盖率和均匀度，与 `minimum` 和可选的 `uniformity` 比较。

## 失败、复验与交付

通用任务同时持件、竞争同一工件或出现资源等待环时，按[并发调度说明](coordination.md)检查实测持件区间、资源归属和阻塞步骤。题面另有明确约束时，在写规划前先[冻结原题要求](requirements.md)。若要把受支持的单件搬运任务继续部署至 RobotStudio，另写设备绑定并按[后端映射](bridge.md)验收两轮原生记录。

原始刻度、关节、物料、信号、工具状态、观测和事件在 `pass-N/trace.json`。`verdict.json` 从证据复算，`run.json` 汇总各轮首错、建议与摘要。`--retry` 按顺序从原始规划分别套用 `strategies`，首个通过即止。最多八项候选，每项可调整 `starts` 中指定任务的启动时间、`navigation` 中的规划参数，或 `process` 的 `speed/overlap/direction`。候选不累加，不能调整题面、设备和判据。无可行解时保留失败轮，退出 1，无 `project.zip`。

`kinematic` 在固定时钟下执行并检查几何。`mujoco` 在此基础上从 MJCF 和关节、轮速、夹持记录做独立子步积分和接触复算，另写 `mujoco.json`。`model.xml` 可加载查看机构，动作与时序保存在规划和记录里。两条路径均未验证驱动扭矩、摩擦、结构强度、自碰或全部连杆之间的接触。选择后端时详读 [MuJoCo 边界](mujoco.md)。

`audit` 重新解析原规划、复算帧与判据、重跑各轮并比对文件和包。原规划按字节绑定。`--backend` 可强制核对指定后端。媒体检查包括正文与图表、首尾时间、清晰度与播放时长，最多取九个时间点比对解码帧。复判用同一套依赖、中文字体与数值环境，避免跨平台浮点或排版差异。摘要可发现误改，不证明第三方身份。视频抽查不能保证每帧都未经修改。

`assumptions` 放假设，`notes` 中的 `title` 和 `text` 放受题目支持的设计说明。`--media` 生成 `report.docx`、`cover.png`、`finish.png` 和无声 `run.mp4`。证据目录保持原样；额外的 PDF、核对截图、另写的报告放在目录外。

## 可复现案例

- [异构交接](../examples/platform/transfer.json)联合使用圆弧、工装坐标、信号、互斥和刚性取放。用 `simulate … --block loaded` 检查接收任务是否超时。
- [双车交叉口](../examples/platform/crossing.json)首轮会相撞，用 `run … --retry` 只推迟北向车辆，检查原始失败和并行下限。
- [住宅喷涂](../examples/platform/interior.json)从已知起点按先验规划，用激光和轮速、陀螺仪观测增量建图，穿门后在带窗开口的墙面加工。覆盖率只针对模拟面。参阅[导航](navigation.md)、[表面剂量](surface.md)和[视频](video.md)。
