# RAM 与三态总线

先区分字数和每字位数。`addressBits` 是单片地址位数，`chipWidth` 是单片数据位宽。`lanes` 片并行拼成一个字，`banks` 组按高位地址选通。总片数为 `banks × lanes`，总容量为 `2^addressBits × banks` 个字，每字 `chipWidth × lanes` 位。

| 目标 | `addressBits` | `chipWidth` | `banks` | `lanes` | 总地址位数 |
|---|---:|---:|---:|---:|---:|
| 4 片 1K×8 扩成 4K×8 | 10 | 8 | 4 | 1 | 12 |
| 2 片 1K×4 扩成 1K×8 | 10 | 4 | 1 | 2 | 10 |
| 8 片 1K×4 扩成 4K×8 | 10 | 4 | 4 | 2 | 12 |

`addressBits` 范围 2–16，`chipWidth` 范围 1–32，`lanes` 范围 1–4，合并后字长最多 32 位。`banks` 可取 1、2、4。单组时省去译码器和共享隧道。四组优先沿用 `compact`，放大间距或强制所有信号走隧道可能触发 `no room for a tunnel`。

## 沿信号查接线

1. `Memory` 把 `A` 低位送到各组 `Addr`，高位译码成独热 `CS`。输入 `Din` 接每组的 `Data`。`Bank` 内部从低位开始拆分和拼回数据，各片共用时钟。
2. `Bank` 只有在 `CS & WE` 为真时才在 `clk` 上升沿写入。3.9.0 分离数据口用 `databus=bibus`，`p0` 地址、`p1` 数据出、`p2` 数据入、`p3` OE、`p4` WE、`p5` 时钟。固定版本 toolkit 的 `ram()` 接线与这组控制端不符，沿用 [models.py](../scripts/models.py) 的 `memory()`。
3. RAM 设 `asyncread=true`，内部 OE 接常量 1。分离口关闭 OE 时可能保留上次输出。每组外部加 `Controlled Buffer`，控制端为 `CS & OE & ~WE`。多组先生成 `Dout0…` 独立输出，布局完成后合并为同名 `DOUT` 隧道和唯一的 `Dout` 输出。隧道只连接同一电路中的同名网络。

## 最小复现

按 [ram.json](../examples/ram.json) 重放。以第一组为例，设 `A=0, Din=165, WE=1, OE=0, clk=0`，只将 `clk` 拨到 1。再设 `WE=0, OE=1, clk=0`，`Dout` 应为 165。改地址即可异步读。`clk` 是输入 Pin，GUI 中用戳工具拨动它。

四组相同片内偏移 `0, 1024, 2048, 3072` 写不同数据后再逐组回读，能发现组间串写。相邻的 `1023/1024` 测译码边界，`4095` 测末地址。写时同时拉高 OE、读后撤销 OE 都预期全 `U`，再结合正常读回和门控逻辑判断禁驱动是否有效。若题目要求低有效、同步读或双向数据口，按题目重建设计和向量。

示例共 23 步、11 条断言。地址 0 保留 165，地址 1 写入 7，第 22 步再读 0。若读到 7，先检查最低地址位是否被屏蔽。扩大检查范围时用 [testgen](testgen.md) 生成 340 行，逐位测试地址隔离和数据完整性。下面的命令同时比较四组两片并行的各套布局。

```bash
out=$(mktemp -d ./memory.XXXXXXXX)
python3 "$Q" testgen "$S/examples/ram.json" -o "$out/rows.json"
python3 "$Q" export "$S/examples/ram.json" --layout auto --steps "$out/rows.json" -o "$out/ram.zip"
```

读 `selectedLayout` 和 `candidates`，按 `images` 打开归档内两层 PNG。`--layout auto` 对四组双路 `ram` 逐一验证候选，优先使用 `--steps`，其次用清单里的 `steps`，两者均缺失时才自动生成。其他拓扑走[通用布局](layout.md)。省略 `--layout` 时只使用原始布局。

在[布局对照](layout.md)中，八片示例的 `hierarchical` 将 `Memory` 交叉从 86 处降到 42 处，`Bank` 从 17 处降到 12 处，两层合计的线距告警从 30 条降到 0 条。基线的 4 条标签告警都源于引脚方向估计错误，按原生朝向复核后，四种布局均无标签重叠告警。分线器位号较小，打印前放大查看。不同参数以本次报告和原图为准。
