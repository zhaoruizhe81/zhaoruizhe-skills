# proteus-auto API 速查

库随 skill 自带在 `vendor/proteus-auto`，核心在 `core/`。
用之前把库目录塞进 `sys.path`：

```python
import sys
sys.path.insert(0, r'<skill 路径>\vendor\proteus-auto')
from core.schematic import Schematic
from core.dsn_builder import DsnBuilder
```

同一个进程里只能有一份 `core` 被导入。如果同时想导 skill 的 `circuit_kit`，
把顺序写对：先 proteus-auto，再 skill 的 `scripts`。

---

## Schematic —— 核心入口

```python
Schematic(name: str, scanner: Optional[ProteusLibScanner] = None)
```

构造时**会扫本机 Proteus 的 `.LIB`** 来建器件引脚表，所以只能在装了 Proteus 的 Windows 机器上跑。Mac 上只能做文档那边的事。

`name` 会成为工程名。

### add

```python
add(ref: str, device: str,
    at: Optional[Point2D] = None,
    part: str = "A",
    rotation: int = 0,
    properties: Optional[Dict[str, str]] = None,
    layer_hint: Optional[int] = None) -> ComponentInstance
```

- `ref` 是位号，要自己保证唯一（`U1`、`K1`、`R9`……）
- `device` 是 Proteus 器件名，必须能在 `.LIB` 里找到。作业常用：`AT89C51`、`BUTTON`、`RES`、`LED-GREEN`、`CRYSTAL`、`CAP`、`7SEG-COM-ANODE`、`7SEG-MPX8-CC-BLUE`、`7SEG-COM-CAT-GRN`、`SOUNDER`、`POWER`、`GROUND`
- `at` 是 (x, y) 网格坐标，可以不传；不传时 `layout_and_route()` 会自己排
- `properties` 用来设 `PROGRAM`、`CLOCK`、`VALUE`

返回的 `ComponentInstance` 有 `.ref` 和 `.footprint`，后者能列引脚：

```python
[p.name for p in inst.footprint.visible_pins()]
```

### connect

```python
connect(*endpoints: str | PinRef, net_name: Optional[str] = None) -> Net
```

端点写法 `"REF.PIN"`。几个要点：

- 引脚名会**自动校验并规范化**成库里的标准名，支持大小写无关前缀匹配
- 8051 的引脚名带 `$`，`$EA$` 必须写全：`"U1.$EA$"`
- 单引脚终端可以只写位号（如 `"PWR1"`），自动取唯一可见引脚
- 三端一次连（`DS1.A` + `P0.0` + `R1.1`）比拆两次成功率高，布线器能一次规划

### tie_power / tie_ground

```python
tie_power(*endpoints, ref: Optional[str] = None) -> Net
tie_ground(*endpoints, ref: Optional[str] = None) -> Net
```

会自动 `add` 一个 `POWER` / `GROUND` 终端再连线。`ref` 必须唯一——同一张图里多次调用会创建多个终端，位号重复会报错。`circuit_kit._next_term_ref()` 就是解决这个的。

### layout_and_route

```python
layout_and_route() -> RoutingResult
```

自动分层布局（Sugiyama）+ A* 布线。失败抛 `RuntimeError`，错误信息里带 `_diagnose_failure()` 的可执行建议。

返回的 `RoutingResult` 有 `stats`，其中 `rounds`、`history_cells`、`attempt_log` 对调布线参数有用。

### render_preview

```python
render_preview(out_path) -> Path
```

离线渲染布局预览 PNG，不开 Proteus。调坐标阶段用它快速看效果。

### build_and_verify —— 全流水线

```python
build_and_verify(out_dir, tag, sim_seconds: float = 2.2)
```

依次做：自动布局 → A* 布线 → 生成 `.pdsprj` → **真机**打开 Proteus 导出原生 `.SDF` 网表 → 100% 集合比对 → ERC 电气检查 → 跑仿真 → 导出 300 DPI PNG。带 `max_retries=2`。

要真机验证就跑这个，只要文件就跑 `DsnBuilder`。

### expected_net_pin_sets

```python
expected_net_pin_sets(include_hidden_power: bool = True) -> List[Set[Tuple[str, str]]]
```

把你 `connect()` 出来的期望网表导成集合列表，供 SDF 比对用。自己写校验时也能直接拿来比。

---

## DsnBuilder —— 只生成文件，不开 Proteus

```python
from core.dsn_builder import DsnBuilder
p = DsnBuilder().build_pdsprj(sch, r'E:\Projects\Proteus\proj\gen\e1_key.pdsprj')
```

写出 `.pdsprj`（ZIP，内含 `ROOT.DSN` 网表 + `ROOT.CDB`），返回路径。

产物体积是个好用的健康检查：用对库约 **17KB**，用错库约 **5.9KB**。

---

## ProteusDriver —— 真机驱动

```python
from core.driver import ProteusDriver, BuildArtifacts

drv = ProteusDriver()   # 自动探测 PDS.EXE 与模板工程
art = drv.build_and_verify(sch, out_dir, tag, sim_seconds=2.2, max_retries=2)
```

`BuildArtifacts` 字段：

| 字段 | 含义 |
|---|---|
| `tag` | 本次构建标签 |
| `pdsprj_path` | 生成的工程 |
| `sdf_path` | Proteus 导出的原生网表 |
| `png_path` / `png_size` | 300 DPI 画布截图 |
| `sdf_result` | 网表比对结果 |
| `erc_errors` | ERC 报错列表 |
| `elapsed_sec` | 耗时 |

内部 `_run_proteus_pipeline` 已经做对了这些图形操作，是踩坑后的成果：

1. `Popen([pds_exe, prj_path])`
2. `_wait_main_window(proc, stem, timeout=25)`
3. `win32gui.ShowWindow(hwnd, SW_MAXIMIZE)` —— **就是这一步，手测一直踩窗口没最大化的坑**
4. `_export_sdf()` 导出原生网表
5. `_check_erc()`
6. `_export_300dpi_png()` → `_format_as_canvas_screenshot()` → `_dismiss_save_prompts(pid)`

`__init__` 里调了 `ctypes.windll.shcore.SetProcessDpiAwareness(2)`，所以拿到的坐标是物理像素。

---

## lib_scanner —— 器件库扫描

```python
from core.lib_scanner import ProteusLibScanner, discover_proteus_home
```

`discover_proteus_home()` 按环境变量 `PROTEUS_HOME` → 若干固定路径的顺序找 Proteus 根目录。**候选表里只有不带版本号的路径**，所以本机装的是带版本号目录（如 `E:\Tools\Proteus\8.17`）就必须显式设环境变量，否则会落到别的版本库上，生成出来的工程加载即崩（`VGDVC.DLL`）。

`ProteusLibScanner` 提供器件引脚表与包围盒，`Schematic` 构造时内部就会用它。需要查某个器件有哪些引脚时：

```python
from core.lib_scanner import ProteusLibScanner
sc = ProteusLibScanner()
print([p.name for p in sc.get("AT89C51").visible_pins()])
```

具体方法名以库里实现为准，`Schematic` 内部用法是 `inst.footprint.visible_pins()`。

---

## 常用端点速查（AT89C51）

```
"U1.P1.0" ... "U1.P1.7"      # 准双向口，内部上拉
"U1.P0.0" ... "U1.P0.7"      # 开漏，必须外部上拉
"U1.P2.0" ... "U1.P2.7"      # 准双向
"U1.P3.0" ... "U1.P3.7"      # 准双向
"U1.RST"                     # 9 脚，接 GND
"U1.$EA$"                    # 31 脚，接 VCC（引脚名带 $）
"U1.XTAL1" / "U1.XTAL2"      # 接 12MHz 晶振 + 22pF×2
```

器件引脚端点：

```
"K1.1" / "K1.2"              # BUTTON 两端
"R1.1" / "R1.2"              # RES 两端
"LED1.A" / "LED1.K"          # LED 阳极 / 阴极
"Y1.1" / "Y1.2"              # CRYSTAL 两端
"DS1.A" ... "DS1.G"          # 7 段（有的器件还有 H / DP）
"DS1.COM"                    # 共阳/共阴公共端
"DS1.1" ... "DS1.8"          # MPX8 的位选
```
