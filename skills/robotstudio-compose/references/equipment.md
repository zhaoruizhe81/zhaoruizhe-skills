# 离线提取 ABB 设备清单

`rsq equipment FILE` 读取单个 `.rslib` 或单站 `.rspag`，输出一份 JSON 清单。它只在内存中读包，不启动 RobotStudio，不执行组件、公式或 RAPID，也不跟随外部库路径。使用仓库已有模块和 Python 标准库。

`rsq equipment DIR` 递归索引最多 1024 个 `.rslib`，同名文件按相对路径区分，跳过的符号链接列在 `skipped_links`。每份有效库件保留独立指纹和 `calibrated=false`，损坏文件列入 `errors` 并令整批退出 1。空目录或根目录不适用时退出 2。索引仅用于发现设备，预检只启用[有独立运动学依据的型号](abb.md)。

在仓库根目录运行。下面的路径指向本机留存的六份 ABB 库件和集成实包，库件由使用者另行准备。

```sh
lib=../robotstudio-compose-workspace/expansion/library
python3 -B scripts/rsq.py equipment "$lib" --report inventory.json
python3 -B scripts/rsq.py equipment "$lib/Robots/IRB120_3_58__01.rslib"
python3 -B scripts/rsq.py equipment "$lib/Tools/ECCO_70AS__03.rslib" --report gun.json
python3 -B scripts/rsq.py equipment "$lib/Equipment/Conveyor Guide 400.rslib"
python3 -B scripts/rsq.py equipment ../robotstudio-compose-workspace/integration/shared/SharedCell.rspag
```

Python 调用时将 `scripts` 加入搜索路径，使用 `from robotics.equipment import extract`。`extract(path)` 接受字符串或 `Path`。`ok=true` 和退出码 0 表示成功读取，可用范围见 `missing`。输入错误抛出 `ValueError`，命令行退出 2。`--report` 要求新文件。

**校准和验收独立进行。** 提取结果始终为 `calibrated=false`。`calibration_evidence` 只登记 PIM 里已有的 `CalibFrames` 数目与来源，未复核的记录标记 `verified=false`。备份中的 `calibration_ref` 保留 `use_robot_calib` 配置名。六份样本和三个实包都没有可用的独立标定证据。提取器不注册新模型，不改变[已验证的运动学组合](abb.md)，不据此断定可达、无碰撞或已交付。

## 选择设备与追溯来源

| 清单字段 | 用法和单位 |
| --- | --- |
| `source`、`format`、`sha256` | 文件名、扩展名、输入原字节的完整 SHA-256。`pim` 与 `pim_sha256` 定位内层文档。`guid` 取 PIM 最后一条保存历史。`pim_version`、`save_version` 和库件 `metadata` 只记录文件给出的值。 |
| `references` | 原站引用的文档 ID、路径和 GUID。`%ABBLIBRARY%/…rslib` 同时给出可抄入原生规划 `assets` 的相对名 `asset`。先独立提取本地库，再比较 `guid` 和机构 `definition`。同名库可能有不同修订。 |
| `mechanisms` | 每个机构有 `id`、`name`、`model`、`document`、`definition`、`links` 和 `joints`。站中 `model` 为引用的库路径，库中为 `MechanismDef.ModelName`。`joints` 按主动轴从 0 编号，`value` 为保存值，`limits` 为 `[下限,上限]`。`unit` 标注转轴 `rad`、直线轴 `m`，未知为 `null`。零轴喷枪也可有机构定义。 |
| `kinematics` | 本地 `ForwardKinematicsDH` 的基座行矩阵、基关节、全部运动学关节、依赖行和分支。`dh` 中 `length_m`、`offset_m` 用米，`rotation_rad`、`twist_rad` 用弧度。`next_joint`、`link` 保留原索引和 `-1` 哨兵。`formula` 只保留原字符串。 |
| `tools`、`mechanisms[].flanges` | `xyz_mm` 为毫米，四元数 `quat` 顺序为 `[w,x,y,z]`。库内 `ModelToolData` 与法兰偏移相对 `link`。工作站 RAPID 手持工具相对法兰，另有控制器、任务、机构 ID 和模块来源。库内各候选 TCP 分开保留。 |
| `components`、`attachments` | 组件、辅助坐标系、父级、装配和附着关系。`world_m`、`local_m`、`base_frame_m` 和附着 `offset` 沿用 PIM 行向量布局，平移在末行，单位米。单列的 `xyz_mm` 是世界位置。普通 `Frame` 与附着偏移不自动转成 TCP。 |
| `geometry` | 通过 `definition` 和 `instances` 关联零件与实例，包含流路径和 SHA-256。`aabb_mm` 为局部 `[最小点,最大点]`，`size_mm` 为三轴跨度。`bodies`、`vertices`、`triangles` 是图形数据计数。 |

工作站的 `MechanicalUnit` 通过 `Mechanism` 绑定站内机构，`MechUnitToTask` 绑定 RAPID 任务，`JointIndex` 确认轴序。各控制器分别读取 `Backups/<控制器>/SYSPAR/MOC.cfg`，按 `ROBOT.use_joint_n` 匹配同名 `ARM`。取 `lower_joint_bound` 和 `upper_joint_bound` 当前值。`*_min`、`*_max` 属于允许配置的范围。仅对已核对的四个六轴 IRB 系列按 `use_robot_type` 解释角度单位。其余未知类型保留原数值并报告缺口。`system.xml` 提供 RobotWare 版本。

工具从 `BACKINFO/backinfo.txt` 登记的任务模块提取。当前沿用原生备份读取器的 `TASK1/2`、`T_ROB1/2` 和静态 `PERS tooldata` 子集。共享控制器还核对 `SYS.cfg` 任务和机械单元组。声明只证明模块中保存了该值。需要确认实际执行所用工具、运动顺序及实测位姿时，继续走[原生验收](pipeline.md)。

## 六份 6.08 安装库样本

以下计数取主图形组。表中库名省略 `.rslib`，摘要缩写用于查找样本。库内 PIM 有版本 3 和 5，部分文件早于 6.08 保存。

| 库件相对名 | 主动轴 / 运动学关节 | 图形流 | 实测摘录 | SHA-256 前 12 位 |
| --- | ---: | ---: | --- | --- |
| `Robots/IRB120_3_58__01` | 6 / 6 | 7 | 运动学基座 Z 为 290 mm，轴 3 为 −90° 至 70° | `30f62d7bc987` |
| `Robots/IRB1200_5_90_STD_02` | 6 / 6 | 7 | 基座 Z 为 399.1 mm，轴 3 为 −200° 至 70° | `515edfba5297` |
| `Robots/IRB2600_12_165_C_01` | 6 / 6 | 11 | 基座 Z 为 445 mm，腕部法兰偏移 `[1030,0,1260]` mm | `c33f51525ca0` |
| `Robots/IRB6700_200_260__04` | 6 / 8 | 12 | 基座 Z 为 780 mm，两条附加从动关节有依赖公式 | `152811f28cad` |
| `Tools/ECCO_70AS__03` | 0 / 0 | 1 | 四个 TCP 的 XYZ 分别为 `[59,0,204]`、`[232,0,304]`、`[275,0,329]`、`[319,0,354]` mm | `2cb470b33c8e` |
| `Equipment/Conveyor Guide 400` | 无机构定义 | 1 | 局部外形 `3033 × 590 × 945` mm，63 个分体、8036 个三角形 | `6c7bbb979f55` |

关节限位按 PIM 的列优先矩阵还原 `A q ≤ b`，对单轴约束按系数符号求上下界并取交集。多轴行另列 `coupled_limits`。有耦合、多项式或缺少独立界时在 `missing` 中说明。关节依赖矩阵与主动轴限位分开记录，避免把 IRB6700 的从动支链算成第七、第八根驱动轴。

图形只覆盖实测的 GFX 19、21 布局。按各面顶点复算局部包围盒，核对三角形索引、分体和整体极值。主组为 1，部分机器人还有组 3，单独列入 `additional`。包围盒描述该图形流在零件局部坐标中的范围。未重建精确实体、关节运动扫掠或接触面。Guide 400 的最高点为 945 mm，实际滚筒工作面仍需按站内射线或实测确定。

输入及单个 ZIP 成员上限 96 MiB，单层展开合计上限 512 MiB，最多两万项。PIM 上限 16 MiB，单个 GFX 上限 32 MiB。只接受常规文件，检查两层 ZIP 路径、链接、重复成员、加密标志和 CRC。拒收 DTD、无效引用、非有限运动学数值、冲突限位和未识别的图形布局。外部库定义、整份缺失的备份和缺少的测量项分别列入 `missing`。

## 聚焦验证

```sh
python3 -B -m unittest discover -s tests -p test_equipment.py -v
RSQ_TEST_LIBRARY=../robotstudio-compose-workspace/expansion/library RSQ_TEST_INTEGRATION=../robotstudio-compose-workspace/integration python3 -B -m unittest discover -s tests -p test_equipment.py -v
```

离线用微型自制库和备份测试混合轴、矩阵列序、错误映射、损坏图形、压缩包边界和缺证。两个环境变量同时设置时另读六份原库及 `one/SingleMove.rspag`、`two/ShortRun.rspag`、`shared/SharedCell.rspag`。分控时两台机械单元都叫 `ROB_1`，同控时喷涂任务为 `SharedVC/ROB_2/T_ROB2`。`ShortRun` 的四个外部引用均与实库 GUID 相符，库件和备份的各轴限位差小于 `1e-5` rad，`tSpray` 与首个喷枪库 TCP 在本例相符。测试不把外部样本写入仓库。
