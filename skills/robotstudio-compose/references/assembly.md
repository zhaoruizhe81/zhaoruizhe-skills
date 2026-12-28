# P21 装配树与工具运动学

[`robotics.assembly`](../scripts/robotics/assembly.py) 读取 `version=3` 规划中的 `assembly` 对象。长度用米，角度用弧度，时间用秒。运动学专项只需 Python 3.10+ 和 NumPy，无需 SciPy、MuJoCo 或 RobotStudio。

## 从回转中心伸出探头

在仓库根目录将 `scripts` 加入 `PYTHONPATH`。以下例子中，底座在世界坐标 `(0.4, -0.2, 0.1)`，转轴中心高出底座 0.35 m，探头 TCP 比滑台低 0.05 m。回转 90° 后，滑台正向指向世界 +Y。伸出 0.3 m 时，TCP 应落在 `(0.4, 0.1, 0.4)`。

```python
import math
from robotics.assembly import Assembly, pose

spec = {
    'base': [0.4, -0.2, 0.1, 0, 0, 0],
    'links': [
        {'id': 'Yaw', 'parent': 'base', 'joint': 'revolute',
         'origin': [0, 0, 0.35, 0, 0, 0], 'axis': [0, 0, 1],
         'limits': [-math.pi, math.pi], 'speed': 1.2,
         'shapes': [{'kind': 'cylinder', 'pose': [0, 0, -0.175, 0, 0, 0], 'size': [0.06, 0.35]}]},
        {'id': 'Radius', 'parent': 'Yaw', 'joint': 'prismatic',
         'origin': [0, 0, 0, 0, 0, 0], 'axis': [1, 0, 0],
         'limits': [0, 0.8], 'speed': 0.3,
         'shapes': [{'kind': 'box', 'pose': [0, 0, 0, 0, 0, 0], 'size': [0.18, 0.04, 0.04]}]},
    ],
    'tools': {'Probe': {'link': 'Radius', 'pose': [0, 0, -0.05, 0, 0, 0]}},
}
a = Assembly(spec)
assert a.names == ['Yaw', 'Radius'] and a.indices('Probe') == [0, 1]
q = a.ik('Probe', [0.4, 0.1, 0.4])
assert math.dist(q, [math.pi / 2, 0.3]) < 1e-9
links, tools = a.fk(q)
assert math.dist(pose(tools['Probe'])[:3], [0.4, 0.1, 0.4]) < 1e-9
q2 = a.ik('Probe', [0.4, 0.2, 0.4, 0, 0, math.pi / 2], seed=q)
assert math.dist(q2, [math.pi / 2, 0.4]) < 1e-9
```

## 数据与变换

`assembly` 必填 `links` 数组和 `tools` 对象。可选 `base` 是虚拟根的世界位姿，默认六个零。每个字段按下表检查，额外字段、非有限数、用布尔值或字符串代替数值都会引发 `ValueError`。连杆和工具共用 ID，格式为 `[A-Za-z][A-Za-z0-9_]{0,30}`。忽略大小写查重，保留 `base`。父节点和工具挂点的拼写须与定义完全一致。

| 对象 | 必填字段与约束 |
| --- | --- |
| 连杆 | `id`、`parent`、`joint`、`origin`、`shapes`。父节点可后置，所有路径必须回到 `base`。支持分叉，禁止缺失引用、自指和环路。 |
| 固定连接 | `joint` 为 `fixed`，共 0 至 32 个。只用连杆公共字段，不占关节下标。 |
| 活动关节 | `joint` 为 `revolute` 或 `prismatic`，合计 1 至 12 个。另需 `axis`、`limits` 和 `speed`。可选 `home` 默认为 0。 |
| 工具 | `tools` 按工具 ID 索引，共 1 至 12 个。`link` 指定挂点，可为连杆或 `base`。`pose` 是 TCP 相对挂点的刚体变换。多个工具可以挂在同一连杆。 |
| 实体 | 每个连杆的 `shapes` 有 1 至 16 个实体。`kind`、`pose`、`size` 必填。中心位姿相对连杆，独立障碍的中心位姿相对世界。`box` 的尺寸为局部 X、Y、Z 全长，`cylinder` 为半径和沿局部 Z 的全长。各维须大于零。`validate_shape(obj)` 返回独立的规范化字典。 |

`axis` 是零位子坐标系中的三维单位向量，可朝任意方向。长度与 1 的差最多为 `1e-6`，舍入偏差会归一化。`limits` 为严格递增的 `[下限, 上限]`，端点可取。`home` 必须在限位内，省略时零位也要满足限位。`speed` 必须为正，转动用 rad/s，移动用 m/s。

`matrix(pose)` 将 `[x,y,z,rx,ry,rz]` 转成 4×4 齐次矩阵，使用右手坐标系和列向量。旋转部分为 `Rz(rz) @ Ry(ry) @ Rx(rx)`，平移在末列。`pose(matrix)` 验证右手刚体变换后返回六个数，俯仰在 `[-π/2, π/2]` 之间。俯仰处于奇点时选 `rx=0`，其余转角由 `rz` 表示。比较姿态时应比较旋转矩阵或相对转角，同一姿态可能对应多组欧拉角。

连杆的世界变换为 `T_parent @ matrix(origin) @ motion(q)`。固定连接的 `motion` 是单位矩阵，移动关节沿 `axis` 平移 `q`，转动关节绕 `axis` 按右手法则转 `q`。`origin` 总是以 `q=0` 定义，`home` 只指定初值。工具和形体的世界变换均为所在连杆的世界矩阵右乘各自的局部位姿矩阵。

## 接口与分支

- `a.spec` 返回补齐 `base` 和活动关节 `home` 的独立装配字典。每次选择原列表中最靠前、父节点已就绪的连杆，得到父先子后的稳定顺序。修改装配时用新字典重新构造 `Assembly`。
- `a.names` 按上述顺序列出活动关节 ID，`a.home`、`a.speeds` 和 `a.limits` 与它一一对应。`a.fk(q)` 接收同顺序的全局关节向量，返回 `(links, tools)`。两个字典均按 ID 给出世界系的 4×4 NumPy 矩阵，`links` 包含 `base`。
- `a.indices(tool)` 返回从根到工具的活动关节在 `a.names` 中的全局下标列表。假设 `a.names` 为 `['Yaw', 'Side', 'Rail']`，`Side` 和 `Rail` 均装在 `Yaw` 上，挂在 `Rail` 的工具返回 `[0, 2]`。共享的祖先轴会影响两边工具，只有固定连接的路径返回 `[]`。
- `a.ik(tool, target, seed=None)` 返回完整关节列表。三维目标只约束世界位置，六维目标同时约束世界位置和朝向。`seed` 默认用 `a.home`，连续求解时可传上一点的全局关节值。`q` 和 `seed` 必须等长且各轴在限位内。工具路径以外的关节原样保留，若种子已满足目标则直接返回其数值。

## 逆解的收敛范围

固定转角后，工具位置是移动关节的仿射函数。纯移动机构直接做带上下限的最小二乘。单转轴机构用目标朝向或转轴法平面内的投影求候选转角，零半径起步时可用下游移动轴定向。仅约束位置时也试相差半周的方向，让双向滑轨有机会直接穿过轴心。每个候选都用正解回代。

非线性求解使用世界系几何雅可比、阻尼最小二乘和关节限位。旋转误差取目标相对当前姿态的旋转向量，半周附近由旋转矩阵的对称部分恢复转轴。每个初值最多迭代 64 次，遇到奇异点或局部极小值时会在有限组确定性初值上重试。验收要求位置误差分量（米）和可选旋转误差分量（弧度）拼接后的二范数不超过 `1e-9`。这是数值求解的停止条件，实际设备的定位精度需单独校验。

未知工具、输入错误、过限或所有候选均失败时抛出 `ValueError`。数值迭代耗尽只表明本轮没有找到满足条件的解。接近奇异点、窄限位或存在多组解时，收敛性和选中的构型都可能受种子影响。可以指定更接近目标构型的种子，或为长路径增加中间点。求解器不保证全局最短关节行程或相邻点构型连续。速度、插补误差、碰撞与后端实测需要另行验证。

从仓库根目录运行 `python3 -B -m unittest discover -s tests -p test_assembly.py -v` 可复核手算坐标、分支隔离、正逆往返、限位和错误输入等[专项测试](../tests/test_assembly.py)。
