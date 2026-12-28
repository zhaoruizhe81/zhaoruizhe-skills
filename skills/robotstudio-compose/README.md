# robotstudio-compose

用 `rsq` 将机器人任务写成可重复执行的 JSON 工程。可以先跑一段带传感器反馈的运动，再从原规划和逐步记录复算轨迹、受力及接触。需要交付 ABB 工作站时，另有 RobotStudio 原生建站、打包和独立重开流程。

## 安装到 OpenCode

从 `zhaoruizhe-skills` 根目录执行以下命令。也可按[合集安装说明](https://github.com/zhaoruizhe81/zhaoruizhe-skills#安装)只检出这个技能。已有同名技能时，请先确认旧目录中的本地修改。

```sh
mkdir -p "$HOME/.config/opencode/skills"
cp -R skills/robotstudio-compose "$HOME/.config/opencode/skills/"
cd "$HOME/.config/opencode/skills/robotstudio-compose"
```

使用 Python 3.10 或更新版本。以下命令在独立环境中安装依赖。只做规划检查时，安装 `jsonschema>=4.18` 即可。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-platform.txt
```

## 运行并复验一个闭环任务

从技能目录运行[传感器对准示例](examples/coupled/align.json)。运行目录必须是新路径。再次运行时请换一个目录名。

```sh
python -B scripts/rsq.py discover --unified
python -B scripts/rsq.py lint examples/coupled/align.json
python -B scripts/rsq.py coupled examples/coupled/align.json --out align-run
python -B scripts/rsq.py audit-coupled examples/coupled/align.json align-run
```

`align-run/steps.jsonl` 记录每个物理步，`align-run/actual.json` 保存控制帧。复验时程序重新运行原规划，核对记录和判据。退出码 `0` 表示当前步骤成功，`1` 表示判据未通过，`2` 表示输入或执行错误。更多命令见 [SKILL.md](SKILL.md)。

| 任务 | 手册 |
| --- | --- |
| 机构生成、轨迹跟踪和接触检查 | [拓扑生成](references/morphology.md) · [闭环执行](references/coupled.md) |
| 传动设计、夹持和加工质量 | [机械校核](references/fabrication.md) · [柔性接触](references/compliance.md) · [工艺质量](references/quality.md) |
| 感知、故障恢复和控制策略迁移 | [在线重规划](references/online.md) · [策略搜索](references/invent.md) |
| 工作站生成与双臂协作 | [原生交付](references/pipeline.md) · [产线调度](references/factory.md) |
| 从自然语言题面独立验收 | [开放题](references/openexam.md) · [实测记录](TEST-RECORDS.md) |

## 环境与范围

通用仿真可在没有 ABB 软件的环境中运行。原生建站与复开需要 Windows 交互桌面、RobotStudio 6.08 和 RobotWare 6.08。视频导出另需 FFmpeg、ffprobe 和字体，详见[平台指南](references/platform.md)。

仓库提供源代码、测试、示例和手册。记录中的 `../robotstudio-compose-workspace/` 指单独存放的历史实测档案。复查自有工程时，将这类路径换成自己的设备库和运行记录目录。缺少外部输入时部分测试会跳过。传动强度、工艺质量及碰撞检查的适用范围见各专项手册。实体设备调试仍需现场验证。

本目录原创内容采用 [MIT 许可证](LICENSE)。ABB 软件、设备库和其他第三方依赖由各自的许可条款约束。
