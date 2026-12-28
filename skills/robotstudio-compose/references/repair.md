# 在外来站副本上调整静态零件

`rsq patch` 离线处理 RobotStudio 6.08 的单站 `.rsstn` 或只含一座站的 `.rspag`。适用对象是已确认与工艺无关的静态叶子零件，例如独立铭牌。工具按原件指纹和站内 PIM ID 定位，保留原站路径、任务、程序、连接、模型与未知成员。不会加载组件、访问外部库或运行控制器。

## 预览和写入

```sh
python3 -B scripts/rsq.py inspect old.rspag --report inventory.json
python3 -B scripts/rsq.py patch old.rspag changes.json --report preview.json
python3 -B scripts/rsq.py patch old.rspag changes.json --out new.rspag --report applied.json
python3 -B scripts/rsq.py inspect new.rspag --report readback.json
```

不带 `--out` 只预览。写入时会重新做预检，输出文件须与原件同扩展名，父目录已存在，输出和各份报告使用不同的新文件名。单独的 `.rsstn` 同样使用这组命令，外部引用仍由原站环境提供。

下例调整两块装饰件。用本次 `inspect` 顶层的 `sha256` 替换示例指纹，从 `stations[0].objects` 取 `id` 和可选的 `uid`。即使两个对象同名也按 ID 分开处理。重新保存或重新打包后需要重新盘点。

```json
{
  "source_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "poses": [
    {"id": "42", "role": "visual", "frame": "world", "yaw_deg": -45},
    {"id": "43", "role": "visual", "frame": "parent", "xyz_mm": [100, 250, 10], "yaw_deg": 90}
  ]
}
```

| 字段 | 约定 |
| --- | --- |
| `source_sha256` | 原始输入文件完整字节的 SHA-256，64 位小写十六进制。对 `.rspag` 取外层包摘要 |
| `poses` | 非空数组。每个对象只能出现一次，任何一项受阻都不发布副本 |
| `id`、`uid` | `id` 必填，正整数字符串，允许 `@42`。可另填非空 `uid` 校验原站 `UniqueId`。对象名只供核对 |
| `role` | `visual` 表示已确认仅供展示。省略、`unknown`、`base`、`tool`、`surface`、`workpiece` 只做受阻预览。声明 `visual` 仍须通过依赖检查 |
| `frame` | 必填。`parent` 使用直接父坐标系，`world` 使用世界坐标系。位置与偏航都是所选坐标系下的绝对目标 |
| `xyz_mm` | 三个有限数，单位毫米。只给位置则保留原始旋转矩阵 |
| `yaw_deg` | 有限数，单位度，按局部 +X 轴在所选坐标系 XY 平面的投影，绕该系 +Z 调整偏航。保留倾斜，单独指定时平移行逐字节不变。前向轴垂直时可单改位置 |

`xyz_mm`、`yaw_deg` 至少填一项。PIM 以米存储平移，使用行向量，世界矩阵为局部矩阵右乘逐级父矩阵。世界目标以父链的刚体逆变换换回局部值。重复字段、额外开关和非有限数均视为输入错误。

## 看报告并处理阻断

`poses[]` 给出请求、对象身份、父链、引用、前后两系位姿和预期变化的矩阵字段。受阻时 `after` 仅为能算出的假设位姿。`dependencies` 列出控制器、仿真任务、附着、接线、组件代码及程序和 EIO 文件路径。`blockers` 汇总本次阻断原因。

| 退出码 | 结果 | 后续处理 |
| --- | --- | --- |
| 0 | `preview` | 核对对象、单位、依赖和变更字段。确认展示用途及工艺点位无隐含依赖后写入 |
| 0 | `patched` | 新副本已通过静态回读。记录 `sha256` 和 `readback`，按 `pending` 做原生复验 |
| 1 | `blocked` | 保留报告和原件，无输出副本。检查指纹、引用、坐标或回读差异 |
| 2 | 输入或执行错误 | 检查 JSON、站文件结构、目录、文件重名或底层读写错误 |

写入限于本地 `Part` 和有本地 `PartDef` 的 `ComponentInstance` 零件，要求矩阵使用可直接定位的 ASCII 数值属性，例如原生 UTF-8 `PIM.xml`。遇到子级、附着、绑定、物理运动、未知目标字段、外部定义、未解析父链、镜像、缩放或剪切时阻断。包含 `CodeBehindLocation` 代码的站可能由组件按名称或常量点位访问布局，整站阻断。程序及 EIO 中命中名称或 UID 字面量也会阻断。该扫描只作提示，可能命中注释，也会漏掉非 UTF-8 名称、数值点位、外部逻辑和间接访问。用途存疑时保持 `unknown`。

改变机器人基座、工具安装、TCP、工作面或工件会影响控制器点位、接近和撤离路径。需要结合原规划、标定、工件坐标和运动学资料重算，再复核逆解、RAPID、任务和信号。`patch` 的 `recomputed` 始终为 `false`，程序与控制器备份不参与修改。

## 静态核对与原生复验

工具只替换 `PIM.xml` 内列出的 `Transform/Row*/X|Y|Z` 数值。临时副本回读后，按清单还原这些数值，检查完整 XML 与原始字节一致，另核对目标位姿、无关布局、控制器、任务、附着与接线。两层 ZIP 按成员顺序检查名称、注释、时间、压缩方法等元数据，未涉及成员逐字节比较解压内容。容器可重新压缩，原有预览图保持原样。原件指纹复核及全部检查通过后，才在输出目录用硬链接发布已核验的新文件。文件系统需支持硬链接。

对只含顶层本地零件的单站 `.rspag`，可直接生成只读复开加载项。所有零件须有唯一名称，站中不得有外部依赖、控制器、附件、接线、脚本或未知组件。保留原件、变更单和候选副本，在 Windows 的空白交互桌面运行中间一条命令。

```powershell
rsq probe old.rspag changes.json new.rspag --out readback
./readback/run.ps1 -Install 'E:/Tools/RobotStudio6.08'
rsq probe old.rspag changes.json new.rspag --evidence readback
```

等 `build.log` 写出 `Recorded reopened` 后再复判。跨机时带回 `probe.json`、`launch.json`、`build.log` 和 `result.json`。复判重算原包与变更单允许的全部修改，核实运行标识、进程、活动站路径和实际解包指纹，逐个比较所有零件的世界矩阵。每个元素允许的绝对误差为 `1e-6`，平移分量单位为米。`verified` 表示本次静态站原生回读通过。`.rsstn`、含依赖或嵌套装配等其他情况需另行复验。静态位姿核对不覆盖控制器播放及碰撞。

定向测试用 `python3 -B -m unittest discover -s tests -p 'test_repair.py' -v`。设置 `RSQ_TEST_NATIVE=../robotstudio-compose-workspace/native` 后追加三套历史包原样往返及工艺对象阻断测试。原生正例为独立创建的双零件展示站，见 [实测记录](../TEST-RECORDS.md)。

## 用原规划和原包核验来源，再按新规划重建

`rsq replan PLAN CANDIDATE REVISED [--out DIR]` 适用于有原规划和匹配原包、需要调整基座、工具、工作面或动作编排的工程。它从空站重新生成。原包只用于核验原规划的绑定关系，包内额外对象、外来程序、人工改线和自定义组件不会随规划迁移。需要保留这些内容时，应先盘点并单独处理。

下面用已存双机八件包预览改为两件的差异，再准备新首跑目录。

```sh
python3 -B scripts/rsq.py replan examples/dual.json ../robotstudio-compose-workspace/native/dual/TwoBatches.rspag examples/variant.json
python3 -B scripts/rsq.py replan examples/dual.json ../robotstudio-compose-workspace/native/dual/TwoBatches.rspag examples/variant.json --out revised-run
```

原规划须与旧包内嵌指纹逐字节匹配。`checks.verify` 先核对原包，绑定失败时返回 `blocked`，不读取新规划，也不创建输出目录。通过后对两份规划分别做校验和动作展开。对比采用当前编译器，历史包未记录的站级指令仍列在 `source_verification.pending` 中。展开结果不作为历史包实际执行记录。

| 报告字段 | 核对内容 |
| --- | --- |
| `sha256`、`source_verification` | 原规划、原包、新规划各自的摘要及原包核验结果 |
| `fields`、`layout` | 原始 JSON 路径的增删改，数组从 0 编号。未改子树按路径合并。布局另算世界位置和偏航 `[x, y, z, yaw]`，单位毫米、度，包含父系变化和引用模型内容 |
| `controllers` | 每个任务角色的控制器、机器人、工具、入口、对应模块和受影响原因。`affected_roles` 与 `unchanged_roles` 只描述规划和展开结果，不保证原生程序字节相同 |
| `actions`、`points` | 按 `Panel_工件序号/展开步骤ID` 核对顺序、指令和目标世界坐标。`jN` 是各自编译时按坐标去重的局部编号，增删点后需结合前后使用步骤核对 |
| `ik.review`、`ik.solve_on_build` | 基座、工具、关联几何变动时保守复核相关角色所有目标，即使世界坐标未变。前者列复核范围，后者列新站首跑需重新求解的全部目标。删除任务标为 `removed` |
| `cell` | `CellProcess.dll` 依赖的初始位置、搬运机、逐件批次、目标槽位、喷涂选择、站级动作和关联角色。`review_surfaces` 标出需核对的工作面 |
| `wires` | 按规划端口对齐并解析为实际控制器名称，区分连线变化和重新验证清单。只改输送时间也要重新验证握手 |

例如，左托盘沿世界 X 平移 25 mm 时，八件样例中搬运任务的 `j3` 至 `j8` 随槽位变化，喷涂点位保持原值。只改变吸具高度和匹配的 TCP 时，搬运目标的世界坐标可能全部相同，仍需用新 TCP 求逆解。托盘槽位和相对设备声明的点会按新几何展开。`process.pick`、`feed`、`paint` 等显式世界坐标由规划独立指定，移动其支撑面后须核实这些坐标及接近、撤离、交接关系。

未给 `--out` 时只返回 `preview`。两份 JSON 内容相同（含只改空白或对象键顺序）返回 `unchanged`，即使指定 `--out` 也不建目录。存在变化且指定全新目录时，`DIR/replan.json` 保存来源指纹、差异、运行标识和待验项，`DIR/first/` 包含新规划、`actions.json`、`Recipe.cs`、`stage.json` 和首跑脚本。发布前核对首跑模式、输入摘要、动作、点位及 STEP 副本，禁止带入旧 `candidate.rspag`。另用 CLI 的 `--report` 时请选择独立文件名。

有变化时，预览和生成均先做[离线预检](preflight.md)。原包绑定不符或新规划推演失败时返回 `blocked`，退出 1，不创建首跑目录。推演失败可从 `first_unmet` 和 `preflight` 定位受影响的动作。

`preview`、`unchanged` 和 `staged` 退出 0，输入或执行错误、输出目录重名退出 2。`staged` 只表示首跑目录已生成，`delivered` 始终为 `false`。按 [Windows 运行说明](run.md) 在 `DIR/first/` 原生求解和首跑，取得新候选包后核对新规划，用同一新包独立解包复开并复判两轮，另查关节连续性和碰撞。原包的两轮证据只对应原包。

专项测试用 `RSQ_TEST_NATIVE=../robotstudio-compose-workspace/native python3 -B -m unittest discover -s tests -p 'test_replan.py' -v`，只读历史证据，在临时目录中生成首跑文件。

在有实测数据的机器上，可用 `RSQ_TEST_INTEGRATION=../robotstudio-compose-workspace/integration python3 -B -m unittest discover -s tests -k test_recomputed_station -v` 核对单机重建。该例同时变更基座、吸具 TCP 和托盘，逐点比对新旧关节目标，再按新槽位核对两轮工件落点。见 [实测记录](../TEST-RECORDS.md)。
