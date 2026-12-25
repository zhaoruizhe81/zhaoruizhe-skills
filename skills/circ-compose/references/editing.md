# 比较和修改已有工程

`Q` 指向 `circ-compose/scripts/circq`。以下命令使用 [固定依赖](setup.md)，输入应为只含内置库的 Logisim-evolution 3.9.0 工程。请保留原件，输出指向新路径。

## 查看差异

```bash
python3 "$Q" diff left.circ right.circ
```

成功比较时退出码为 0。`changed` 覆盖主电路、接口、元件属性、实例层次和网络。`circuits` 只列变化的电路，新增和删除的电路另有 `status`。各项含义如下。

| 字段 | 读法 |
|---|---|
| `main` | 主电路的前后名称。 |
| `interface` | 以 Pin 坐标为键，值为改动前后的 `[标签, 方向, 位宽]`。 |
| `components` | 按库、元件名和锚点定位，比较 XML 中显式保存的属性。`null` 表示对应一侧没有该元件。 |
| `hierarchy` | 父层实例锚点及其引用的电路名。 |
| `networks` | `removed` 和 `added` 分别列出修改前后各网络的端口集合。端口描述包含元件、可用的标签、端口名和实际坐标。只有一个端口的集合也会显示，便于定位断线。 |

判断连通性看 `connectivityChanged`。在元件锚点固定时，XML 排序、无电气意义的拆线、转角和孤立线段不影响端口分组。同名隧道按电路连接。仅改标签且保留连接时，端口分组保持不变。原生重存可能省略显式默认属性，此时 `changed` 可以为 `true`，`connectivityChanged` 仍为 `false`。

元件移动按原位置删除、新位置新增报告。比较以元件端口为单位，Splitter 位分配等逻辑配置看 `components`。遇到无法解析的端口几何或重名端口会报错。相同的网络分组不证明功能等价，功能验收使用测试向量。

## 预览修改，再验证副本

每份 `patch.json` 修改一个电路，选择 `rename` 或 `bus`。例如在没有父实例的 `Top` 中同时重命名两个引脚，可以写成以下形式。

```json
{"circuit":"Top","rename":{"O0":"Left","O1":"Right"}}
```

`rename` 从原名映射到新名，按同一份原始接口同时替换。目标引脚须有唯一标签，新名以英文字母开头，由字母、数字和分隔单词的单下划线组成。顶层向量使用改名后的引脚名。

要把 `Mem` 的两个互斥三态输出合成 `Dout`，可以先省略 `parents` 运行预览。预览返回 `ready=false` 时，从 `issues` 查看缺失项，从 `parents` 读取该工程所有调用位置。核对后把 `parents` 数组加入补丁，再次预览。完整示例如下。

```json
{
  "circuit": "Mem",
  "bus": {"prefix":"Dout", "count":2, "label":"DOUT", "width":1},
  "parents": [
    {"circuit":"Top", "loc":"(360,220)", "ports":{"Dout0":"Dout", "Dout1":"Dout"}}
  ]
}
```

```bash
python3 "$Q" patch top.circ patch.json
python3 "$Q" patch top.circ patch.json -o merged.circ --steps rows.json
python3 "$Q" diff top.circ merged.circ
python3 "$Q" verify merged.circ --steps rows.json
```

- `bus` 要求编号自 0 连续，`count` 为 2 至 256，`width` 为 1 至 64。`prefix` 成为输出名，`label` 为共享隧道名。可选 `offset` 是新输出相对第 0 号引脚的水平偏移，默认 80，须为 10 的非零倍数。碰线、位宽或方向冲突会报错。
- 每个直接父实例各写一项，包括非主电路内的实例。`loc` 是该实例在父电路的锚点。`ports` 必须完整列出受影响端口，其他端口自动保留。子电路改名引脚时，每个实例也须填写 `ports`，内容与 `rename` 相同。重复、过期、多余或缺失的映射会阻止应用。
- `ready=true` 表示在内存副本完成改动并核对了目标和父层的端口分组。`connections` 列出改名或移位的实例端口，以及原来同网的 `peers`。引脚名称长度可能改变实例宽度，未改名的输入也可能移位。重布线按父电路统一处理，受影响网络的路径可能改变。自定义外观、旋转实例等若缺少几何信息会停止。
- 只有 `-o` 才进入原生重存、重开和发布流程。预览不接受 `--steps`。未给向量时功能状态为 `unchecked`。布线依赖固定版本 toolkit 的 `edit._build_grid` 和 `edit._route_fanout`，升级依赖时重跑 `test_editing.py`。

示例中 `Top.O0`、`Top.O1` 原来分接两路独立输出。合并后两者都接到同一实例的 `Dout`，非选中输出原先的高阻期望也要随之更新。若 `SEL=0` 选 `A`、`SEL=1` 选 `B`，可用以下两行区分两路。合并操作不会生成互斥使能逻辑，需自行在设计和向量中覆盖总线竞争及禁读行为。

```json
[
  {"in":{"A":1,"B":0,"SEL":0},"expect":{"O0":1,"O1":1}},
  {"in":{"A":1,"B":0,"SEL":1},"expect":{"O0":0,"O1":0}}
]
```
