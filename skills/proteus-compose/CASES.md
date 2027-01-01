# 可选案例管理

`case list` 读取随包索引与本机安装收据。`case search` 的多个词须全部命中。使用精简构建或新增案例时，给查询命令加 `--release` 即可读取另一份目录。查目录不会下载、安装或运行案例。

以下示例在 Core 根目录运行。准备与该 Core 同批的可信 `../release/release.json` 和 `../release/archives/counter.zip`。单独下载的 ZIP 可在 `install` 时通过 `--archive 路径` 指定。

```sh
python -BS prq.py case list
python -BS prq.py case search STM32 PWM
python -BS prq.py case info counter --release ../release/release.json
python -BS prq.py case install counter --release ../release/release.json
python -BS prq.py case verify counter
python -BS prq.py case review counter -o ../counter-result.json
python -BS prq.py case doctor
python -BS prq.py case remove counter
```

默认存储在用户主目录的 `.local/share/proteus-compose/cases`。各操作均可用同一个 `--store 目录` 指向独立位置。回执用新的 JSON 路径，放在 Core 和存储目录外。`doctor` 可加案例编号。`remove` 校验成功后把目录移到 `backupPath`，原位置空闲时可改名回 `restorePath`。

换版前保留旧 Core。先用新 Core 和目标发行确认差异，以下操作只更新已安装的案例。单独升级可把 `--all` 换成 `counter`。最后一条为可选回滚操作。

```sh
python -BS prq.py case outdated --release ../release/release.json
python -BS prq.py case update --all --release ../release/release.json
python -BS prq.py case versions counter
python -BS prq.py case rollback counter --core ../old/proteus-compose --release ../old/release/release.json
```

若批量更新或回滚中断，用 `python -BS prq.py case recover --store 原存储目录` 复核并按逆序撤销整批未完成的变更。使用默认存储可省略 `--store`。无需旧版 Core 或旧 ZIP。`clean` 表示无需恢复，`recovered` 会列出恢复的案例。遇到目录冲突或摘要不符，保留日志、备份和现有目录。恢复本身中断后可重复执行。此流程验证过进程被终止的情况，未验证物理掉电。

升级以清单与原件摘要为准。`incompatible` 表示 Core 绑定不匹配，`damaged` 表示本地文件或收据需检查。批量升级先校验全部待换入包，遇到普通写入错误时尝试恢复。切换期间避免并发修改。版本备份保存在存储目录的 `.versions` 下，不包含旧 Core。回滚默认取最近一份，也可指定 `--backup 备份编号`。

安装会核对发行清单、ZIP、案例原件和 Core 绑定。复判前重新校验，可再给 `verify` 和 `review` 传入 `--release` 对照可信来源。复判会在本机执行案例提供的 Python 脚本。只选用可信清单与配套包。历史包需通过 `--core` 指定当时的 Core，换版后清单摘要通常会变化。

## 历史发行与手工复判

[14 个案例与下载说明](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/main/cases/proteus-compose) · [11 个案例合集，内含配套 Core](https://github.com/zhaoruizhe81/zhaoruizhe-skills/raw/refs/heads/main/cases/proteus-compose/proteus-cases.zip)

合集覆盖四键八灯、矩阵键盘、数码管、PWM 与蜂鸣器、计数器、STM32F103 与 Blue Pill、STM32F401、OLED 与 I²C、FreeRTOS、传感器与通信协议、关节伺服加固版。解压后在 `proteus-cases/` 运行 `python -IBS review_all.py`。只需 Python 3.10+。单包使用同一批次的 Core，旧版本可从对应的 Git 提交取回配套文件。

执行包不需要下载案例。案例的测量原件固定在[完整版本 c297f74d](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose)。每个独立案例目录都有 `manifest.json`、`review.py` 和对应的判据。保留与清单匹配的执行包，在解压目录以外创建结果文件。

| 选择 | 复判内容 | 原档案 |
| --- | --- | --- |
| `joint` | 位置、通信、保存和重启，选验屏幕点阵 | [关节](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose/build/joint) |
| `dual` | 双控制器、编码器与 24 组同步和故障试验 | [双轴](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose/build/dual) |
| `demo` | 两版布局、测量副本、终端和屏幕，项目交付附件另取 | [独立演示](https://github.com/zhaoruizhe81/zhaoruizhe-skills/tree/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose/build/demo) |

```sh
python -IBS /path/to/dual/review.py --core /path/to/proteus-compose -o dual.json
python -IB /path/to/joint/review.py --core /path/to/proteus-compose --pixels -o joint.json
```

`--pixels` 适用于 `joint` 和 `demo`，需要 Pillow。脚本和清单必须来自可信的同一批构建。切换引擎前先复核案例绑定，不在新包上覆盖旧文件。业务条件或原始输入变化时重新采集，并保留先前版本。
