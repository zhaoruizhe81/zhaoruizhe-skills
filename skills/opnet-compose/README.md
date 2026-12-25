# opnet-compose

用一份 JSON 描述网络、节点、进程和仿真场景。`opq` 能生成 OPNET Modeler 14.5.A 原生工程，回读磁盘模型，在命令行运行仿真，并从交付 ZIP 重新编译复跑。普通交付无需打开 Modeler 图形界面。

## 先在本地试跑

按[仓库安装指南](https://github.com/zhaoruizhe81/zhaoruizhe-skills#安装)选择 `opnet-compose`，保留整个目录。在技能目录下运行以下命令。离线步骤只需 Python 3.10 或更新版本的标准库。

```sh
./opq validate examples/star.json
./opq plan examples/mesh.json --out build/mesh-plan
python3 -m unittest discover -s tests -q
```

查看 `build/mesh-plan/plan.json` 中的节点坐标、端口分配和布局评分。`--out` 指向新路径，重复运行时换一个目录。

## 生成和验证原生工程

原生操作需要一台配置好 OPNET、EMA 与仿真许可、VS2010 amd64、Python 和 MSYS Bash 的 Windows 主机。按[运行手册](references/operations.md)设置 SSH 和安装路径，将下方 `opnet-win` 换成自己的主机别名。含 Proto-C 的清单会在远端编译运行，使用外来清单前请审阅代码。

```sh
export OPQ_HOST=opnet-win
./opq doctor
./opq compose examples/mesh.json --out build/mesh
./opq verify examples/mesh.json --out build/mesh --level L3
```

成功后查看 `build/mesh/mesh_lab.zip`、`verification.json` 和 `preview/network.svg`。图纸由 EMA 快照绘制。需要真实界面截图时另做 [L4 复核](references/gui.md)。

| 任务 | 入口 |
| --- | --- |
| 比较链路利用率、时延和负载 | [星型实验](references/manifest.md) · [清单](examples/star.json) |
| 组合子网、设备、队列和状态机 | [通用建模](references/graph.md) · [队列示例](examples/queue.json) |
| 检索模型属性、定义参数和场景覆盖 | [属性指南](references/attributes.md) · [嵌套属性示例](examples/attributes.json) |
| 查 EMA 与内核函数、复查已有结果 | [手册索引](references/manual.md) · [离线复判](references/offline.md) |

本目录的工具、文档和示例采用 [MIT 许可](LICENSE)。OPNET 软件、模型库、官方手册和许可证需自行准备。模型目录和手册索引从使用者本机安装中生成。
