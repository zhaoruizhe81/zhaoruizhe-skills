# 原生工作站的布局与离线扫掠

[`Scene`](../scripts/robotics/volumes.py) 接收 `planning.read_plan` 返回的规范化规划。`compile_plan.poses` 先合成原生父坐标系，场景再将毫米、度换成米、弧度。保留原生世界原点与负坐标。`place`、`sweep` 的输入和命中记录的 `at_mm` 均使用**世界毫米**。

## 调用约定

以下代码在仓库根目录、`scripts` 已加入 Python 搜索路径时运行。双机样例的工件从进料位送到取件位，吸具沿竖直方向接触工件，提起时再分别检查吸具和持件。

```python
from planning import read_plan
from robotics.volumes import Scene

p = read_plan('examples/dual.json')
scene = Scene(p)
assert scene.layout_issues() == []
pro = p['process']
pick = pro['pick']
above = [*pick[:2], pro['clear']]
assert scene.sweep('piece', pro['feed'], pro['paint']) is None
assert scene.sweep('piece', pro['paint'], pick) is None
scene.place('Panel_1', pick)
assert scene.sweep('tool', above, pick) is None
scene.remove('Panel_1')
assert scene.sweep('tool', pick, above) is None
assert scene.sweep('piece', pick, above) is None
```

初始静态场景只含已建模的固定物。`place(name, xyz)` 按工件顶面中心新增或更新同名静止件，适用于待取件、中转件和已码放件。再次移动前用 `remove(name)` 移除，防止自交。`remove` 对不存在的工件无操作，固定设备始终保留。`sweep` 不改变任何状态。

`relative(kind, a, b, start, end)` 检查吸具或喷嘴从 `a` 移到 `b` 的同时，工件从 `start` 移到 `end` 的情形。先在工件坐标系内扫掠，再按同一比例恢复世界坐标 `at_mm` 和 `part_mm`。工具停驻时传入相同端点。并行速度轨迹未经原生测量时，[预检](preflight.md)只把这种相对运动命中列为风险。

| `sweep(kind, a, b, *, certain_only=False)` 的 `kind` | 端点参考位置 | 检查几何 |
| --- | --- | --- |
| `piece` | 工件顶面中心 | 从顶面向下延伸一个工件高度，输送和持件共用 |
| `tool` | 吸具下接触面中心 | 从接触面向上延伸一个吸具高度 |
| `nozzle` | 喷嘴 TCP | 只判断点是否进入障碍内部，未覆盖枪身和喷幅 |
| `link` | 某一姿态下连杆中心线两端 | 检查零半径线段，命中只告警。比例沿连杆长度计算 |

`describe()` 返回独立 JSON 快照。`frame` 为 `world`，`units` 标明长度和角度。`objects` 列出参与检查的箱体，`pose` 为 `[中心X, 中心Y, 中心Z, 偏航]`，`size` 为局部长宽高，`name` 和 `role` 一起标识子体。`robots` 记录基座位姿，`movers` 记录参考点和尺寸。`simplifications` 列出近似，`pending` 记录缺少几何的固定库件。快照不含动作和场地边界。

## 建站前的布局检查

`scene.layout_issues()` 返回问题列表。每项含 `code`、`reason`、`suggestion`、`objects`、`obstacle` 和世界毫米坐标 `at_mm`。确定问题排在风险提示之前，`approximate=true` 只告警。检查仅使用规划中的固定布局，`place` 和 `remove` 不会改变检查结果。

### 取件支承 `unsupported_pick`

单机工件的初始顶面中心取世界坐标 `process.pick`。底面高度等于顶面高度减工件高度。底面落在世界 Z=0 时按地面整面承托。其余位置按几何寻找同高的固定箱体顶面，包含托盘、中转台、其他箱体和自动支座，不要求存在名为 `source` 的设备。双机取件由[滚筒布局约束](plan.md)检查走料宽度、接缝和 `surface`，不套用整块平板承托条件。

从工件底面矩形逐块扣除同高台面在世界 XY 平面中的投影。每条台面边界将尚未承托的凸多边形分成内外两部分，保留外侧碎片继续检查其他台面。这样可处理任意偏航和多块无缝拼接，重叠部分只扣一次。即使四角与中心都已承托，内部孔洞仍会留下未覆盖区域。高度比较使用 `1e-9 m` 浮点余量，忽略面积不超过该余量乘以凸片最大轴向跨度的数值碎片。

`at_mm` 保留取件顶面中心，`bottom_z_mm` 是底面世界高度，`uncovered_mm2` 是未覆盖总面积。`objects` 记录工件及对覆盖有贡献的台面。`uncovered_at_mm` 给出最大剩余凸片内的一点，`obstacle` 和 `gap_mm` 指该点正下方最近的已建模顶面及垂直间距。地面记作 `ground`，没有下方参考面时为 `null`。例如将[单机样例](../examples/single.json)的取件台降低 200 mm，底面仍在 350 mm，下方台面变为 150 mm，未覆盖面积为 240000 mm²。删除台面后，该点距地面 350 mm。

普通箱体底面只要有缺口就报告确定问题。STEP 工件的实际接触面未知，包围盒底面部分悬空只告警。若整块底面都找不到同高支承，则按声明的尺寸和原点报告支承缺失。未建模库件不参与支承证明。检查只判断几何覆盖，不评估强度、摩擦、倾覆或台面自身如何固定。

### 固定实体穿插 `static_overlap`

固定箱体与自动支座逐对检查公共 Z 轴及双方各自的局部 X/Y 轴。任一轴分离或仅相切即可放行。全部投影重叠超过 `1e-9 m` 时记录穿插。`depth_mm` 是沿分离轴将两者移到刚好接触所需的最小平移距离。`at_mm` 取水平交叠多边形内的一点，高度取重叠区间的中点。`objects` 列出两个布局名，`obstacle` 取其中第二个。

Guide 400 的三块近似包络不做同机互检。与其他设备相交时，同一对设备只记录首个命中子体的风险，`depth_mm` 仅对应这对相交子体。地面只作为零高度支承参考，机器人外壳、未建模设备和已放工件不参加固定实体两两检查。

## 首次穿插与接触

固定箱体可绕 Z 任意偏航，移动箱体保持水平且世界偏航为零。对公共 Z 轴、世界 X/Y 轴和固定箱体局部 X/Y 轴分别计算两个投影严格重叠的线段比例区间，再取交集。这样可发现两个端点之间的窄挡板，也能排除仅擦过旋转箱外角的路径。每轴保留 `1e-9 m` 的浮点余量。纯接触、仅一瞬间擦边、终点刚好落在支撑面均返回 `None`。零长段可检查当前姿态是否已经穿插。

命中返回最早的 `fraction`（0 至 1）、输入参考点的插值 `at_mm`、原生对象名 `obstacle`、子体 `role` 和布尔值 `approximate`。比例取进入穿插区间的边界，起点已在内部时为 0。相同比例优先确定命中，再按名称和角色排序。`approximate=false` 仅确认给定线段与已建模几何发生穿插。`true` 只表示风险。

默认查询返回所有命中里最早的一项。若先遇到风险包络，可对**原线段**再次调用 `scene.sweep(kind, a, b, certain_only=True)`。此时跳过近似障碍，返回最早的确定穿插，比例仍相对于原线段。移动体本身属于近似模型（连杆、STEP 工件或 STEP 吸具）或没有确定命中时，结果为 `None`。`certain_only` 仅接受关键字传参。

## 原生几何依据和边界

- [Runtime.Make](../scripts/rs608/Runtime.cs) 与 [CellBuilder.Place](../scripts/rs608/CellBuilder.cs) 先旋转固定箱体再定位顶面中心。托盘、中转台、取件台和额外箱体均按该约定下移半高。任务机器人基座世界高度为正时补 `名称_stand`，边长 550 mm，从世界 Z=0 延伸至基座，支座保持世界轴向。
- `Equipment/Conveyor Guide 400` 需声明 `surface`。6.08 双机和变体样例的 `build.log` 记录外框为 3033 × 590 × 945 mm，[实测滚筒面](../TEST-RECORDS.md) 约为 774.97 mm。[规划](plan.md) 中该工作面为世界高度 775 mm，外框顶为 945 mm。离线模型为 400 mm 宽走料带下方和两侧各 95 mm 的包络，中央上界取 `surface`，侧边上界取外框顶。包络内部包含空隙，三者均只告警，未还原单根滚筒、护栏或支脚。
- STEP 工件和吸具只取规划声明的尺寸。扫掠命中时，只要任一方采用 STEP 包围盒，就只告警。初始取件缺少支承按上文的底面覆盖规则判断。实际尺寸、原点和实体形状仍需原生核验。
- 调用方负责逐段提供轨迹、姿态近似以及取放时序。扫掠不复现关节插补、转动体积、机器人外壳、自碰撞、双机互碰或支撑稳定性。离线结果不能替代原生首跑和独立复开。

从仓库根目录运行 `python3 -B -m unittest discover -s tests -p test_volumes.py -v` 可复核上述几何边界。若有新版实测目录，可一并检查返修规划 `revision.json`。

```sh
RSQ_TEST_INTEGRATION=../robotstudio-compose-workspace/integration python3 -B -m unittest discover -s tests -p test_volumes.py -v
```
