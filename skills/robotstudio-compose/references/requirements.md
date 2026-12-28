# 从原题冻结可测要求

`requirements` 只读题面与可选的规则文件，先于候选规划运行。出题人先确定对象 ID、单位、容差和验收范围，保存冻结文件与独立记录的 `fingerprint`。编排人可调整动作、速度或规划内的 `checks`，复验时始终交给 `judge` 同一份原题和冻结文件。适用于[通用版工程](platform.md)的运行目录及 `project.zip`。

## 用现有示例复验

在仓库根目录执行，以下输出均用新路径。`--report` 放在工程目录之外。安装依赖见[平台指南](platform.md)。复验含媒体或 MuJoCo 的历史工程也需要原来的后端、字体和媒体工具。

```sh
python3 -B scripts/rsq.py requirements examples/platform/briefs/transfer-requirements.md --out review/transfer.json
python3 -B scripts/rsq.py run examples/platform/transfer.json --out review/transfer-run
python3 -B scripts/rsq.py judge examples/platform/briefs/transfer-requirements.md review/transfer.json examples/platform/transfer.json review/transfer-run/project.zip --report review/transfer-result.json
```

普通题面保持原有字节。下面两份规则文件各自引用原文，已有工程可跳过 `run`，将最后一个位置参数换为原运行目录或压缩包。

```sh
python3 -B scripts/rsq.py requirements examples/platform/briefs/airport.md --rules examples/platform/briefs/airport-requirements.json --out review/airport.json
python3 -B scripts/rsq.py run examples/platform/airport.json --out review/airport-run
python3 -B scripts/rsq.py judge examples/platform/briefs/airport.md review/airport.json examples/platform/airport.json review/airport-run

python3 -B scripts/rsq.py requirements examples/platform/briefs/gasket.md --rules examples/platform/briefs/gasket-requirements.json --out review/gasket.json
python3 -B scripts/rsq.py run examples/platform/gasket.json --out review/gasket-run
python3 -B scripts/rsq.py judge examples/platform/briefs/gasket.md review/gasket.json examples/platform/gasket.json review/gasket-run/project.zip
```

## 如何写新题

**直接写受控中文。** 每个验收行用 `验收`、空格、唯一编号、全角或半角冒号开头。以下九行展示全部句式，可按题意选用。括号与坐标分隔符用半角，数字用十进制，句末 `。` 可省略。匹配整行，遇到带验收前缀的未知句式会报错。

```text
验收 start：工件 boxA 初始中心 (1,2,0.5) 米，误差≤0.001 米。
验收 buffer：工件 boxA 第 1 次释放中心 (2,2,0.5) 米，误差≤0.001 米。
验收 delivery：工件 boxA 第 2 次释放时间≤10 秒。
验收 finish：工件 boxA 最终中心 (3,2,0.5) 米，误差≤0.001 米。
验收 tip：机器人 armA 最终末端 (3,2,0.8) 米，误差≤0.002 米。
验收 ready：信号 arrived 末态为真。
验收 park：机器人 probe 在 10～20 秒静止于 (4,2) 米，偏航 0 弧度，位置误差≤0.02 米，偏航误差≤0.02 弧度。
验收 stroke：机器人 probe 第 1 次减第 2 次读数为 0.50±0.02 米。
验收 time：总时长≤25 秒。
```

**另写结构化要求。** 例如题面第 1 行为 `25 秒内完成转运，工件落座后人工复核。`，可用下列文件作为 `--rules`。`line` 从 1 开始，包括空行和标题。`source` 是该行中唯一出现的连续原文片段。允许同一原文对应多个要求。顶层可加 `brief_sha256` 锁定配套题面的原始字节，两个历史题示例均使用该字段。

```json
{
  "version": 1,
  "requirements": [
    {"id": "limit", "kind": "duration", "line": 1, "source": "25 秒内完成转运", "maximum": 25}
  ]
}
```

受控行和独立文件可以共用。编译时先按行序取受控条款，再按数组顺序追加独立要求。共 1 至 256 项。缺少可执行条款、重复编号、错误出处、未知类型、多余字段、重复 JSON 键或非法参数均终止冻结。规则只接受固定字段的 JSON 数据，不执行表达式、脚本或命令。

### 一句有多个条件时

题面第 1 行为“转运总时长不超过20秒，且必须在10秒内完成第二次释放。”时，可以让两条规则都引用整句。

```json
{
  "version": 1,
  "requirements": [
    {"id":"cycle", "line":1, "source":"转运总时长不超过20秒，且必须在10秒内完成第二次释放。", "kind":"duration", "maximum":20},
    {"id":"second", "line":1, "source":"转运总时长不超过20秒，且必须在10秒内完成第二次释放。", "kind":"release_deadline", "item":"part", "index":2, "maximum":10}
  ]
}
```

只留 `cycle` 时，整句都有出处，第二个条件却没有规则检验。`judge` 报 `condition_missing`。把 `second` 的期限放宽到 20 秒，或把序号换成 1，都会报 `condition_mismatch`。按上面的完整合同，若工件在 14.95 秒第二次释放，20 秒总时限通过，10 秒释放时限失败。若 8.50 秒完成第二次释放、12.50 秒结束，则两项都通过。

`requirements` 的返回报告和 `judge` 都从原题逐行核对，按以下字段区分出处、条件和实测结果。

- `coverage.citation_gaps` 保留按原文引用范围得出的缺口。`coverage.atoms` 列出可识别的条件、原文行列、预期值、完整引用该条件的 `cited_by` 和参数也一致的 `covered_by`。行列从 1 开始。同一行有多个期限时，各自按引用范围、类型、工件标识（若原文写明）、序号和秒数匹配。
- `coverage.issues` 列出可识别的缺项和冲突。`uncovered` 在原有引文缺口基础上略去单独的连接词，并补上引用中遗漏或写错的条件。只写释放位置、只写总时间或在其他行引用相同数字，都不能代替释放期限。新增的 `release_deadline` 必须能与引文中的时限对应。
- `coverage.manual` 保留尚需人工判读的文字，包括已被引用但未能独立核对语义的片段。上例之外的“工件落座后人工复核”、机场与盖板第 9 行的故障复验仍须另查。直接核对 `scope_complete`、`status` 和 `results`，单看 `uncovered=[]` 或退出码 0 不能确认全题通过。

普通文字只识别有限句式，包括“总时长不超过20秒”“25 秒内完成转运”“10秒内完成第二次释放”“工件 part 第 2 次释放时间≤10 秒”“第二次释放须在十秒内完成”“第二次释放截止时间为10秒”和“信号 loaded 末态为真”。支持十进制秒数、阿拉伯数字序号、常见一至九十九的中文整数和“首次”。

“机器人 arm 在10秒内完成工件 part 的第二次释放”中，`release_deadline` 只核对 `part` 的释放序号和时间，执行者 `arm` 留在 `coverage.manual`。原文没写工件 ID 时由出题人绑定 `item`。跨句指代、其他措辞、对象映射和单位仍需人工确认。例如机场题把推板绑定为 `Pusher`，盖板题用 `GlueOn` 指代胶阀。

## 可复用的规则

每项共有 `id`、`kind`、`line`、`source`，还须完整填写下表各类型的字段。长度为米，时间为秒，角度为弧度，坐标在世界系中给出。ID 以英文字母开头，限 48 位，可含字母、数字、下划线、连字符。索引从 1 开始。详见[机场规则](../examples/platform/briefs/airport-requirements.json)、[盖板规则](../examples/platform/briefs/gasket-requirements.json)和[工件中转题](../examples/platform/briefs/transfer-requirements.md)。

| `kind` | 字段 | 实测依据 |
| --- | --- | --- |
| `duration` | `maximum` | 末帧仿真时刻上限 |
| `scene` | `size` | 场地 `[长,宽]` |
| `fleet` | `robots` | 完整的机器人 ID 到 `mobile`、`arm` 或 `gantry` 映射 |
| `solid` | `object,shape,pose,size,motion` | 实体 `box` 或 `cylinder`，中心 `[x,y,z,yaw]`，三维尺寸，全部 `[t,x,y]` 运动关键帧。静态用 `[]`，墙和夹具按箱体核对 |
| `item` | `item,when,at,tolerance` | `start` 或 `end` 帧的工件中心与 `[x,y,z]` 的距离 |
| `release` | `item,index,at,tolerance` | 从持件变为空手的第 `index` 次释放时该工件中心的距离误差 |
| `release_deadline` | `item,index,maximum` | 从仿真零时计时。跨机器人按指定工件从持件变为空手的先后计数，取第 `index` 次释放完成帧的 `t`，须小于或等于 `maximum` 秒。次数不足判失败，其他工件的释放不计入 |
| `position` | `robot,at,tolerance` | 末帧 TCP 的三维距离误差 |
| `signal` | `signal,value` | 信号末态布尔值。中文条款用 `真` 或 `假` |
| `base` | `robot,when,at,tolerance,yaw_error` | 初态 `start` 或末态 `end`，`at=[x,y,yaw]`，平移和偏航分开限差 |
| `vehicle` | `robot,radius,max_speed` | 差速底盘半径、设备限速和逐帧车心实测峰值速度 |
| `navigation` | `robot,max_distance,max_error,min_scans` | 全程相邻车心位移之和、各导航扫描估计位置与同帧真值的最大距离、扫描总数 |
| `samples` | `robot,target,windows,min_range,max_noise` | 顺序互不相交的闭区间 `[[起秒,止秒],…]`，每窗一次且无额外读数。检查传感器参数和首个命中实体 |
| `stationary` | `robot,at,tolerance,yaw_error`，可选 `window` | 检查基座、偏航、轮角、关节和 TCP，报告末端累计路程。固定基座上的机械臂同样须静止。缺省采用首次至末次采样区间，需至少两次读数。指定 `[起秒,止秒]` 时可无采样，边界向外取相邻帧，轨迹须覆盖整段 |
| `delta` | `robot,first,second,expected,tolerance` | 两次均命中，按指定机器人采样顺序计算 `读数[first] - 读数[second]`。差的绝对值上限用 `expected=0` |
| `switches` | `robot,threshold,values` | 每次采样分别写不同信号，核对阈值、测得开关、下一帧信号和末态，`values` 为按次排列的布尔数组 |
| `surface` | `surface,origin,u,v,size,holes` | 指定平面的世界原点、正交单位轴、二维尺寸和全部局部开口 `[左,下,宽,高]`，开口顺序可变 |
| `coverage` | `surface,robot,max_width,max_cell,minimum` | 每次指定扫描的工具幅宽和网格边长上限、无越界、有效面覆盖率下限，比例用 0 至 1 |
| `clearance` | `surface,robot,waiting,signal,minimum` | 扫描结束后，处理头投影退到板外并达到最小距离才可置位。检查初始假、首次置位、发信和等待动作，以及等待方从初帧到置位帧均在板外 |
| `rounded_path` | `surface,robot,signal,inset,radius,height,max_error,max_seam,max_speed` | 用内偏置、半径和法向高度确定理论轮廓。在唯一连续开阀区间逐角核对圆弧几何、绕行方向、圈数、三维偏差、首尾距离和逐帧速度 |

`samples` 在底盘半高处沿实测朝向发射水平射线。按观测时刻插值场景实体，对偏航箱体和竖直圆柱解析求交，把场地边界与量程一并比较。并列最近的目标、被遮住的目标、仅命中边界均判失败。读数差只约束数值，要求命中指定对象时需配合 `samples`。停车期间的微小往返即使在停车容差内也会触发 `stationary`，静止比较保留 `1e-8` 的浮点余量。

后三项加工要求都须引用同一合同中声明的 `surface`。`coverage` 把开工具时的原始 TCP 线段、轴向、参数和时间交给[平面剂量算法](surface.md)，强制使用冻结的几何和 `max_cell` 作为复算网格上限。删掉规划中的孔，仍按原题孔边界检查越孔开枪。

### 板外放行

`clearance` 将两个 TCP 投影到冻结板面的局部坐标系，以外接矩形的板边为界。板内距离为负，边界为零，板外为正，角外按到最近顶点的欧氏距离计算。通孔仍在外缘以内。距离须大于 `1e-9` 米才算板外，落在边或顶点均不通过。

首次置位前一帧须已完成扫描。处理头在该帧和置位帧都须位于板外，两帧较小的有符号距离记为 `retreat`，还须达到 `minimum`，比较保留 `1e-9` 米数值余量。`minimum=0` 时仍检查板外条件。等待方从初帧到首次置位帧逐帧检查，最小有符号距离记为 `min_clearance`，无需达到处理头的退让量。`head_outside` 和 `waiting_outside` 分别报告双方的位置判定，`issued` 和 `waiting` 核对双方当时是否在设置和等待同一信号的真值。

### 四角圆弧

`rounded_path` 将开阀时的实测 TCP 转到冻结板面坐标系，由点到圆角矩形的平面距离和高度差计算三维偏差。`max_error` 约束整圈逐帧偏差。圆角插补还要单独满足下列条件。

- 四个理论圆心分别距相邻两条板边 `inset + radius`，法向高度为 `height`。每个角用一个或多个连续的 `arc` 动作走完。每段从动作首个带标签帧的前一帧取起点，结合中间帧和末帧重建空间圆，至少需要三个非共线实测点。
- 逐段核对有向法向、三维圆心和半径，并检查每个弧帧到理论圆的距离。同角分段须同心、同向、首尾相接，允许在分段接点开关阀形成整圈接缝。折线补角、竖直小弧及遗漏切点均会失败。
- 每角须从一个理论直边切点走到另一个。按整圈方向累加相邻弧帧绕理论圆心的有向转角，逆时针为 `π/2`，顺时针为 `−π/2`，中途不得反向。几何距离的数值余量为 `1e-6` 米，法向角与累计转角的数值余量为 `1e-6` 弧度。

`corner_checks` 用以板中心为原点的局部坐标符号 `[u,v]` 标出每个角，列出分段数和各项误差。`sweep` 是绕理论圆心的有向投影转角。`corners` 只计通过的角，`arcs` 记录实测弧动作数。检查依据是重放帧和对应动作，帧间任意时刻的切向连续性、实体通孔加工质量、胶厚和粘接强度仍需另检。

## 指纹、重放与结果

正式评分时，把 `requirements` 返回的 `fingerprint` 独立留存，运行 `rsq judge BRIEF CONTRACT PLAN PROJECT --fingerprint HASH`。省略该参数仍会重编并比对合同自身，但若规则和合同同时被替换，单靠文件内的摘要无法辨别新旧版本。

`brief_sha256` 覆盖原题原始字节，包括换行和 BOM。合同内嵌 `rules_text`，`rules_sha256` 覆盖独立规则文件的原始字节，无独立文件时使用编译条款摘要。`compiled_sha256` 覆盖全部编译条款。`fingerprint` 覆盖除自身以外的完整合同，按 UTF-8、键排序、紧凑 JSON 计算 SHA-256。输出文件只允许新建。冻结后修改外部规则文件不会改变原合同。换题或调整验收条件时应重新冻结并保留版本记录。指纹能核对内容一致性，出题时间和签发人需由外部记录证明。

为兼容历史合同，写入磁盘的 `version=1` 合同仍以 `uncovered` 记录原始引用缺口。条件覆盖只出现在返回报告中，每次从原文和已绑定规则重新计算，不把推断条件写回合同。旧合同无需重新冻结，原指纹仍有效。

`judge` 先校验原题字节和重编合同。复验时用 `--fingerprint` 传入出题人另行留存的指纹，失配即返回 `invalid_contract`。随后调用原工程 `audit_path` 核实原规划、逐轮证据、确定性重放及交付包。只在重放通过且工程成功后，按最终成功轮重新解析场景并读取与清单摘要匹配的 `trace.json`。题面计算直接使用这些帧和观测值，规划里的 `checks` 和 `verdict.json` 不参与题面阈值选择。`results` 逐项列出原文、期望和实测，失败附 `first_unmet`。`reproduced=true` 且 `plan_ok=true` 仍可能得到 `ok=false`。

| 退出码 | 状态与含义 |
| --- | --- |
| 0 | `frozen` 已写入合同。即使冻结成功，也须查看条件缺口和待核项 |
| 0 | `requirements_passed`，识别范围完整且各条实测通过。`covered_passed` 只表示合同已列规则通过，`scope_complete=false`，普通文字和人工项仍待核对 |
| 1 | `requirements_review`，已列规则通过，但可识别条件缺失或参数不符。`requirements_failed` 表示至少一条已列规则实测未通过，其他缺口仍列在 `coverage.issues` |
| 1 | `invalid_contract` 原题或合同失配，`unreproduced` 重放失败，`project_failed` 复现了失败工程 |
| 2 | 冻结输入错误、文件已存在、原题或规划读取错误等执行异常 |

聚焦回归使用 `python3 -B -m unittest discover -s tests -p test_requirements.py -v`。测试覆盖一句多条件、时限漏写与冲突、截止帧、未发生的释放和七份旧合同的指纹，并保留偏位、错误命中、测量中转动、回位不足、删孔、圆弧、放行、改题、改写合同、轨迹篡改与成功重试轮选择等回归。
