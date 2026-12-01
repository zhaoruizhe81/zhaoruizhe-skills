# 开源生态：谁做了什么，我们该用哪一层

`.pkt` 的逆向已经完成多年，有四个公开项目能读写或解密它。选型的关键不是「谁星多」，
而是「它做到哪一层」——容器层、模型层、还是验收层。

| 项目 | ★ | 做到哪一层 | 能给的直接帮助 | 给不了的 |
|---|---|---|---|---|
| `aacanadaa/packet-tracer-pkt-format` | 35 | **容器 + 类型化模型 + 生成器 + 审计 + 自动评分** | 本技能的唯一依赖：`decode/encode_bytes`、`Lab()`、`tools/` 27 个脚本、PT 4.1–9.0.1 | 不封装 GUI；格式属性（样式类）无 API |
| `mircodz/pka2xml` | 79 | 容器编解码（pka/pkt ↔ XML） | 需要处理 `.pka` 评分文件、或想看最小编解码实现时用它 | 无模型、无校验、无生成 |
| `axcheron/ptexplorer` | 69 | 容器编解码（Python） | 代码短，适合考古学习、或做交叉验证 | 同上 |
| `Punkcake21/Unpacket` | 37 | 单向解密 | 手工排查「这个文件到底能不能解」 | 不能写回 |

## 主库：aacanadaa/packet-tracer-pkt-format

### 它到底做了什么

- **两个容器家族全支持**：PT 4.1 到 9.0.1，byte-exact codec。验收证据是
  `encode(decode(f)) == f` 在 **1058 个真实容器**上字节级一致。
- **类型化模型**：不是字符串拼 XML，而是有 schema 的对象树（`src/pkt_core`）。
- **生成器**：`Lab()` + `add_device()` + `link()` + `save()`，内置 9.0.1 设备模板。
- **十三条造实验的硬规则**（thirteen rules）和**门禁链**（gate 0 → gate 6）。
- **验收**：`tools/verify_in_packet_tracer.sh`，在 PT 9.0.1 headless 下真机打开。
  重打包文件在 7.3.1 / 9.0.1 都 PASS，渲染差异 92 / 1,600,000 像素（差异来自运行计时器）。
- **自动评分**：`tools/scoring.py`、`tools/make_scored_lab.py`、`tools/activity.py`
  ——`.pka` 评分实验的生成与判分。

### 一个必须知道的安装事实

```bash
pip install packet-tracer-pkt-format     # 只装 src/pkt_core（解码/编码/模型/Lab）
```

`tools/` 里的 27 个脚本**不在 pip 包里**，不能 `import`。要用必须 clone 仓库：

```bash
git clone --depth 1 https://github.com/aacanadaa/packet-tracer-pkt-format /tmp/pktlib
ls /tmp/pktlib/tools      # audit_links.py audit_ios_commands.py pt_accept.py scoring.py …
ls /tmp/pktlib/docs       # CAPABILITIES.md CONFIGURATION.md PT901_COMPATIBILITY.md …
```

这也是本技能 `pkt_lint.py` 存在的理由：把最常用的那部分自检**内置成零依赖脚本**，
不必为了跑一次 lint 去 clone 12MB 仓库。

### tools/ 里值得抄的设计（按价值排序）

| 脚本 | 核心设计 |
|---|---|
| `audit_links.py` | 只问「这根线的两端能 up 吗」，不看谁生成的。四类缺陷：无 interface 块 / shutdown / routed+trunk / trunk 对 access |
| `audit_ios_commands.py` | 用真实 pkt 语料建「PT 认过这些命令」白名单，逐行判 `ATTESTED`/`UNATTESTED`——解决「语法对但 PT 静默丢弃」 |
| `pt_accept.py` | 只认窗口标题 `Incompatible File -- Cisco Packet Tracer`；明确禁用截图 OCR（弹框可能晚于截图） |
| `pt_runtime_verify.py` | 每个 stage 先写 evidence 再允许失败，做不到抛 `StageFailure`，绝不报未看到的成功 |
| `pt_bisect.py` | 文件打不开时二分删链路定位，不靠猜 |
| `lab_api.py` | `add_device(..., ios_config=[...], pc_ip=(ip,mask,gw))` 一次配好设备+IP，避免「只连线不配口」 |
| `build_configured_lab.py` | PC—SW—R—R—SW—PC 全通实验模板，`--loopbacks N` 批量加环回 |

### docs/ 里必须读的三份

- `CAPABILITIES.md`：每类字段的 XML 位置与验证状态（✅ 已验证 / 📖 只读）。
- `CONFIGURATION.md`：`RUNNINGCONFIG` 就是 `show running-config` 纯文本；加载成功的四条硬要求。
- `PT901_COMPATIBILITY.md` / `LEGACY_FORMAT.md`：向下兼容边界，决定 6.2/7.x 能否直接用库生成。

## 什么时候用别的

- 要读/写 `.pka` 评分文件，或想对照最小编解码实现 → `pka2xml`。
- 想快速确认「这个文件能不能解」而不装库 → `Unpacket`（只读）。
- 做格式考古、写自己的解析器时想看另一种实现风格 → `ptexplorer`。

## 一个反面教训（和 Power BI 那种技能对比）

Power BI 的 PBIR 格式里，视觉格式属性是 `additionalProperties: {}`——写什么都过 schema 校验，
所以全网没有一个开源项目去做「格式属性写入」，只能靠官方主题 schema 反推属性名。

`.pkt` 不存在这个问题：格式是**闭合**的，字段位置固定且已被 1058 个样本验证。
所以这里的瓶颈不是「没人写」，而是「我们没去读」——库早就把读取、审计、验收、评分都做完了，
技能只用了其中 4 个函数（`load` / `devices` / `dump_links` / `set_*` / `save`）。

结论：**这个技能的优化方向不是「再造一套」，而是「把库已有的能力接进来 + 把最常用的零依赖内置」。**

## 版本锚点

- 本技能验证环境：PT **9.0.1.0858**；样本 `corpus/samples/sample_lab.pkt`（7 设备 5 线）。
- 库生成的 `.pkt` 默认 9.0.1；**6.x/7.x 一律用同版本原生文件当底稿做手术**。
- `pkt_core` 的 `decode()` 返回带 `.xml`（bytes）的 Container；`encode_bytes(xml, fmt)` 回写。
