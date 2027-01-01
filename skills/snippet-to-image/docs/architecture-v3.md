# snippet-to-image 3.7.0 工程规划与验收

> 本文记录 V3 的行为和命令。当前版本请看 [snip 使用指南与迁移表](../references/cli.md)。

V3 保留原来的渲染命令和两套引擎。Pillow 处理文字、日志和数据表，Playwright 按需启动离线 Chromium。重构围绕三个实际问题展开。写图失败时如何保住原件，混合批量任务怎样避免继承错误，以及换一台机器后怎样定位出图差异。

日常操作见[技能说明](../SKILL.md)和[参数与输入格式](../references/renderer-selection.md)。本页记录迁移决策、扩展方法与验证结果。[V2 设计稿](architecture-v2.html)保留作历史对照。

## 3.7 新增 Microsoft Access 2019

[教学管理图册](access.md)展示 7 个视图、16 种页面组合。运行 `python3 -B scripts/render_snippet.py --batch examples/access.json` 可重建 34 张静态图。[清单](../examples/access.json)从[同一份目录](../examples/access/school.json)选取表、查询、窗体和报表。学生档案按学号筛选子窗体，报表按班级分组。命令和输入格式见[Access 使用说明](../references/renderer-selection.md#microsoft-access-2019)。

![Access 按班级查询的三张表和条件网格](../examples/access-query.png)

[视图配置](../scripts/apps/access.py)负责标签和当前对象，[内容解析器](../scripts/content/access.py)校验字段、关系和记录。普通表格和 JSON 可独立出图。[原生读取器](../scripts/content/access_native.py)按需调用 MDB Tools，从本地 `.accdb` 和 `.mdb` 提取表结构、主键、关系和保存的查询文本。只有选中数据源才导出记录。查询结果由调用方提供，窗体和报表由[离线模板](../gui/access/)按数据源重绘。程序不执行 SQL、宏或 VBA，也不写回数据库。

## 3.6 新增 SQL Server Management Studio

[成绩库图册](ssms.md)展示 SSMS 18 和 19 的 13 个视图、21 种页面组合。运行 `python3 -B scripts/render_snippet.py --batch examples/ssms.json` 可重建 42 张图。[清单](../examples/ssms.json)共用一个[本地目录](../examples/ssms/gradebook.json)，让对象树、设计器、关系图、查询和权限页使用相同的库表名称。替换数据见[SSMS 使用说明](../references/renderer-selection.md#sql-server-management-studio)。

![SSMS 查询窗口同时显示成绩明细和课程汇总](../examples/ssms-query.png)

[SSMS 适配器](../scripts/apps/ssms.py)复用编辑器高亮和表格解码。`--input` 展示查询全文，`--sql-file` 通过 [split_tsql](../scripts/sql_split.py) 按 `GO` 分批。过程、触发器和多语句查询中的分号保留。目录、查询、结果文件都受输出保护。[ShowPlan 解析器](../scripts/content/showplan.py)只解析给定的 XML 或 JSON 算子树。窗口、对象树、表格和关系图均在[本地模板](../gui/ssms/)内排版，渲染器不连接数据库。

## 3.5 新增 Windows 10 和 11 客户端

[客户端清单](../examples/windows-client.json)用同一台教学电脑 `PC-101` 展示 17 个视图的 33 种页面组合。运行 `python3 -B scripts/render_snippet.py --batch examples/windows-client.json` 可重建[全部 37 张样图](windows-client.md)。`win10` 和 `win11` 固定系统外观，`windows` 默认选 11。输入字段和命令见[客户端使用说明](../references/renderer-selection.md#windows-10-和-11)。

![Windows 11 开始菜单与居中的任务栏](../examples/win-start.png)

[客户端快照](../examples/windows-client/school.json)和[服务器快照](../examples/windows-server/school.json)描述同一间机房。核对域实验时可从下表按行查看两端。样例中的配置、命令回显和事件均为演示数据。渲染器离线排版，不执行命令、加入域或访问网站。

| 核对内容 | Windows 客户端 | Windows Server 2019 |
| --- | --- | --- |
| 计算机与域 | [计算机名](../examples/win-domain.png) · [加入域](../examples/win-join.png) · [登录](../examples/win-login.png) | [AD 中的计算机和用户](../examples/ws-ad.png) |
| 自动取址 | [连接详细信息](../examples/win-details.png) · [IPv4 属性](../examples/win-dhcp.png) | [DHCP 租约](../examples/ws-leases.png) |
| 名称解析与门户 | [CMD](../examples/win-cmd.png) · [Edge](../examples/win-edge.png) | [DNS 记录](../examples/ws-dns.png) · [IIS 绑定](../examples/ws-bindings.png) |
| 课程资料盘 | [映射 Z 盘](../examples/win-map.png) · [文件列表](../examples/win-files.png) · [安全权限](../examples/win-security.png) | [文件夹共享](../examples/ws-sharing.png) · [权限列表](../examples/ws-security.png) |
| 组策略 | [PowerShell 日志](../examples/win-powershell.png) · [本地组策略编辑器](../examples/win-policy.png) | [组织单位的策略链接](../examples/ws-gpo.png) |

本机管理场景还包括[控制面板](../examples/win-control.png)、[设置](../examples/win-about.png)、[设备属性](../examples/win-device.png)、[磁盘管理](../examples/win-disks.png)、[服务](../examples/win-services.png)、[注册表](../examples/win-registry.png)、[事件查看器](../examples/win-events.png)和[任务管理器](../examples/win-tasks.png)。可对照 [Windows 10 开始菜单](../examples/win10-start.png)、[文件资源管理器](../examples/win10-files.png)和[任务管理器](../examples/win10-tasks.png)查看两个系统的布局差异。

## 3.4 新增 Windows Server 2019

[机房示例](../examples/windows-server/school.json)把域控制器、DNS、DHCP、门户网站和共享文件夹放在同一个教学场景里。运行 `python3 -B scripts/render_snippet.py --batch examples/windows-server.json` 可按[清单](../examples/windows-server.json)重建十九张无标题栏的 PNG。向导显示安装前的选择，事件页读取单独的[演示日志](../examples/windows-server/events.csv)。示例使用虚构的学校、账户和记录。

![Windows Server 2019 中文服务器管理器仪表板](../examples/ws-dashboard.png)

| 视图 | 样图 | 核对内容 |
| --- | --- | --- |
| `dashboard`、`roles` | [仪表板](../examples/ws-dashboard.png) · [事件](../examples/ws-events.png) · [添加角色和功能](../examples/ws-roles.png) | 管理器读取各角色的告警数。向导区分已经安装的文件服务和待安装的 AD DS、DNS。 |
| `dns` | [正向查找](../examples/ws-dns.png) · [英文反向查找](../examples/ws-reverse.png) | `www.school.example` 指向 `10.20.30.10`，同一地址的 PTR 指向主机 `lab-dc01.school.example`。 |
| `dhcp` | [地址池](../examples/ws-pool.png) · [租约](../examples/ws-leases.png) · [作用域选项](../examples/ws-options.png) | 地址池从 `.100` 到 `.209`，排除 `.200` 到 `.209` 后可分配 100 个地址。租约页仅列出示例内的五条记录。 |
| `ad`、`gpo` | [用户和计算机](../examples/ws-ad.png) · [组策略管理](../examples/ws-gpo.png) | 同一个“计算机教室”组织单位，分别查看学生组和映射课程资料盘的策略链接。 |
| `iis` | [网站](../examples/ws-sites.png) · [功能视图](../examples/ws-iis.png) · [绑定](../examples/ws-bindings.png) · [默认文档](../examples/ws-documents.png) | `School Portal` 在 80 和 443 端口各有一项绑定，首个默认文档是 `index.html`。 |
| `ipv4` | [网络连接](../examples/ws-connections.png) · [IPv4 属性](../examples/ws-ipv4.png) | 第一块网卡使用静态地址和本机 DNS。第二块网卡自动获取 IP 和 DNS。 |
| `sharing` | [共享](../examples/ws-sharing.png) · [安全](../examples/ws-security.png) · [权限表局部](../examples/ws-permissions.png) | 学生组有三项读取相关权限，机房管理员另有修改和写入权限。勾选项来自输入，不计算最终有效权限。 |

[应用注册](../scripts/apps/windows_server.py)按视图检查 `--panel`，更换数据或子页时清除继承的选中项。[数据解析](../scripts/content/windows_server.py)只向页面传递所需的显示字段。事件导出保留记录顺序、原始消息和换行。[管理器](../gui/windows-server/manager.js)、[MMC 控制台](../gui/windows-server/mmc.js)、[IIS](../gui/windows-server/iis.js)和[属性对话框](../gui/components/windows-properties.js)共用本地 SVG 图标。页面离线排版，不读取服务器或修改配置。见[字段和命令](../references/renderer-selection.md#windows-server-2019)。

## 3.3 新增 Cisco Packet Tracer

运行 `python3 -B scripts/render_snippet.py --batch examples/packet-tracer.json`，可用[分支网络示例](../examples/packet-tracer/branch.json)和本地日志重建[清单](../examples/packet-tracer.json)中的十一张图。样例中的链路状态、PDU 和终端记录是演示数据。

![思科 Packet Tracer 逻辑工作区，含串口、无线和两个有线网段](../examples/pt-workspace.png)

| 视图 | 样图 | 读图要点 |
| --- | --- | --- |
| `topology` | [只显示拓扑和端口](../examples/pt-ports.png) · [中文工作区选中 R1](../examples/pt-logical.png) | R1 与 R2 之间的红折线表示串口。两端绿三角表示示例中两端均为 `up`。SW0 与 PC1 的两端状态不同。 |
| `desktop`、`config` | [PC 桌面](../examples/pt-desktop.png) · [IP 配置](../examples/pt-config.png) · [IPv4 局部](../examples/pt-ipv4.png) | 选中 PC0，按 IPv4、IPv6 前缀显示掩码及前缀长度。没有 DHCP 租约记录时保留空地址。 |
| `terminal`、`console` | [命令提示符](../examples/pt-pc.png) · [末屏标注](../examples/pt-ping.png) · [IOS CLI](../examples/pt-ios.png) | [PC 日志](../examples/packet-tracer/pc.txt)用黑底白字，[IOS 日志](../examples/packet-tracer/ios.txt)用白底黑字，两者都由[终端组件](../gui/components/terminal.js)排版。 |
| `browser`、`setup` | [Web Browser](../examples/pt-browser.png) · [WRT300N 设置](../examples/pt-setup.png) | 网页只呈现[给定的地址与文字](../examples/packet-tracer/page.json)。WRT0 的 DHCP 地址池从 100 至 149，共 50 个地址。 |

界面参考 `packet-compose` 采集的 Windows 实机画面。[工作区](../gui/packet-tracer/workbench.js)和[逻辑画布](../gui/packet-tracer/topology.js)使用本地 SVG 绘制工具栏、设备与连线，不嵌入参考截图。[工程读取模块](../scripts/content/packet_tracer.py)仅在输入 `.pkt` 或需要展开规划时调用 `packet-compose`，将当前视图的显示字段交给离线页面。带坐标的 JSON 及所有内置样例可单独渲染。参见[输入格式与命令](../references/renderer-selection.md#cisco-packet-tracer)。

## 3.2 新增华为 eNSP

一个校园网示例演示五种界面。运行 `python3 -B scripts/render_snippet.py --batch examples/ensp.json` 可按[清单](../examples/ensp.json)生成九张图。样例中的网络、日志和 HTTP 响应均为演示数据。

![从校园网规划绘制的 eNSP 工作区](../examples/ensp-workspace.png)

| 输入 | 样图 | 关键区别 |
| --- | --- | --- |
| [规划 JSON](../examples/ensp/campus.json) 和 [原生拓扑](../examples/ensp/campus.topo) | [橙色图标及接口](../examples/ensp-ports.png) · [选中路由器](../examples/ensp-native.png) | 两份文件对应同一批设备及接口。规划里的状态决定红绿指示点，缺失状态时用灰点。 |
| 同一工程中的 PC1 | [基础配置](../examples/ensp-config.png) · [IPv4 局部标注](../examples/ensp-ipv4.png) | `--node PC1` 读取终端地址。双栈规划中的前缀拆成 IPv4 掩码和 IPv6 前缀长度。 |
| [PC 命令行](../examples/ensp/pc.txt) 和 [路由器日志](../examples/ensp/vrp.txt) | [PC](../examples/ensp-pc.png) · [末屏及丢包统计](../examples/ensp-ping.png) · [VRP](../examples/ensp-vrp.png) | `terminal` 黑底白字，`console` 黑底黄字，两者均按终端实际列宽重放，框选可见记录。 |
| [HTTP 记录](../examples/ensp/http.json) | [Client 与下载弹窗](../examples/ensp-client.png) | 地址和响应按纯文本显示，不发起请求。 |

界面参照 `ensp-compose` 留存的 eNSP 1.3.00.200T 实机截图和[公开操作图](https://bbs.huaweicloud.com/blogs/410474)。[工程解析](../scripts/content/ensp.py)将 UUID 连线转换成设备名及接口名，只传递当前视图需要的字段。AR2220 的两组 GE 接口连续编号，S3700 切换到 GE 后重新从 1 编号。渲染器只读取指定文件，未读取设备目录中的启动包或运行设备。

[工作区](../gui/ensp/workbench.js)和[拓扑画布](../gui/ensp/topology.js)使用本地 SVG 与浏览器文字测量。画布把同一对设备间的多条链路分开，给设备名和端口名留出空间。内置 PC 与 VRP 共用[终端组件](../gui/components/terminal.js)。常用命令和限制见[华为 eNSP](../references/renderer-selection.md#华为-ensp)。

## 3.1 新增 Hadoop 与 Spark Web UI

在项目根目录运行下面的命令，即可从两份本地 JSON 快照生成十张无标题栏的 PNG。示例使用合成的集群和作业数据。渲染过程离线进行，不访问集群，也不执行作业或 SQL。

```sh
python3 -B scripts/render_snippet.py --batch examples/bigdata.json
```

| 快照 | 页面与样图 | 数据如何关联 |
| --- | --- | --- |
| [Hadoop](../examples/bigdata/hadoop.json) | [NameNode](../examples/hadoop-namenode.png) · [DataNodes](../examples/hadoop-datanodes.png) · [单节点](../examples/hadoop-datanode.png) · [YARN](../examples/hadoop-yarn.png) | 节点容量来自磁盘卷，集群汇总在役节点。`--node worker02` 和 `--node 192.0.2.12` 选中同一台双卷节点。YARN 的计算资源单独提供。 |
| [Spark](../examples/bigdata/spark.json) | [Jobs](../examples/spark-jobs.png) · [Job](../examples/spark-job.png) · [Stages](../examples/spark-stages.png) · [Stage](../examples/spark-stage.png) · [Executors](../examples/spark-executors.png) · [SQL](../examples/spark-sql.png) | `DailySales` 的查询 0 关联作业 1，作业 1 关联阶段 1、2。阶段 2 的四个任务累计 GC 200 毫秒。按数字 ID 选取，无需按行号换算。 |

[批量清单](../examples/bigdata.json)对每个页面指定 `view`。单独取图时，先用 `--preset` 和 `--view` 选择页面，再用 `--region` 截取可见区域。例如只截取单台节点的卷信息，或只保留作业依赖图。

```sh
python3 -B scripts/render_snippet.py --preset hadoop --view datanode \
  --input examples/bigdata/hadoop.json --node worker02 --region volumes --output volumes.png
python3 -B scripts/render_snippet.py --preset spark --view job \
  --input examples/bigdata/spark.json --job-id 1 --region dag --output dag.png
```

两个模板通过 [bigdata.py](../scripts/apps/bigdata.py) 注册。[HDFS 与 YARN 快照解析](../scripts/content/hadoop.py)区分逻辑块和副本，保留 RPC、数据传输和 Web 端口的不同用途。[Spark 快照解析](../scripts/content/spark.py)检查作业、阶段、任务、执行器和 SQL 算子的引用及依赖关系。输入字段、单位和最小示例见[快照格式](../references/renderer-selection.md#hadoop-和-spark)。

页面结构参考 [Hadoop 3.4.2 的 HDFS 前端](https://github.com/apache/hadoop/tree/rel/release-3.4.2/hadoop-hdfs-project/hadoop-hdfs/src/main/webapps)、[Spark 3.5.7 作业页面源码](https://github.com/apache/spark/tree/v3.5.7/core/src/main/scala/org/apache/spark/ui/jobs)和 [Spark Web UI 指南](https://spark.apache.org/docs/3.5.7/web-ui.html)。

## 基线与边界

- 迁移前保存工作区和已安装技能的只读对照副本。基线有 72 个命令行选项，62 个软件与视图组合，242 个测试。13 份清单可独立重建 85 张图，另外 6 张没有清单的散图不计入通过数。
- 同机兼容的判据是原选项及原本唯一的缩写含义不变，无版本清单沿用旧规则，V2 清单仍区别缺省、`false` 和 `null`。默认样图逐张比较 PNG 字节与 DPI。跨机器先核对字体、Chromium 和依赖，再解释像素差异。
- 保留无标题栏、零外边距、原分页命名、先成功的页可用、遇到首个错误停止等约定。输入参数有错时应指明清单项、语句或页码。不得执行被渲染的命令、SQL、脚本和单元格。

## 3.0 重构的实施顺序

下表沿用最初的五个工程阶段编号。它们均已在 3.0.0 中完成。

| 阶段 | 修改范围 | 验收与回退 |
| --- | --- | --- |
| 3.0 文件和资源 | 在写图前登记输入，同目录临时文件写完再替换。给分页输出记账。文字、表格、组合图和 GUI 共享尺寸预算。 | 同名源图、别名、越界 DPI、写盘失败、过大画布均在损坏文件之前停止。缩页只处理能核实来源且内容未变的旧页。缓存不确定时保留文件。 |
| 3.1 请求和注册 | CLI 与清单共用类型信息。应用声明视图、默认外观、可用字段及特殊约束。V2 分开处理类型转换、合并、适用性和来源。 | `grid:true` 配 `ansi:false` 仍是表格。IDEA 和 Eclipse 之间切换时清掉上一项目的树。验证旧清单、混合批次、缩写、命名和错误定位。 |
| 3.2 界面表达 | 区分软件外观版本、界面语言、布局缩放、导出倍率及 DPI。支持按语义名称截取局部、给可见控件标注。 | 旧命令不进入新增后处理。没有对应版本、语言或目标时明确报错。检查裁剪、标注位置、缩放和上下文隔离。 |
| 3.3 可复现与安装 | 保留宽松的日常依赖说明，另记实测版本。把诊断、样图清单、差异图、安装备份与恢复固化在仓库。 | 基础安装可以单用 Pillow。干净副本、本机全局分别重建所有旧样图。先在临时目标演练恢复，发现全局有独立改动则保留它。 |
| 3.4 维护与性能 | 发布版本、列举可用功能、记录加模板的步骤、提供小规模基准和持续集成检查。 | 区分同机字节验证和通用环境功能测试。性能报告给出输入规模、耗时与测量范围。避免在运行时扫描用户目录或依赖外部服务。 |

## 请求怎样走到 PNG

```text
CLI / JSON → 参数定义与类型转换 → 来源明确的只读请求
                                   ↓
                           软件和视图规则 → 渲染计划
                                   ↓
                     Pillow 页面 / 浏览器单页 → 输出保护与发布
```

### 参数与应用的边界

V3 的渲染入口为 `render_snippet.py`，V8 起由 [snip](../scripts/snip.py) 分发命令。[options.py](../scripts/core/options.py) 将输入、样式、窗口、终端、Xshell、数据库、Java、Notebook、数据包、虚拟机、网络和集群参数分成十二组。每个选项声明一次类型、默认值和互斥组，命令行和清单共享这些信息。最终的只读 `Request` 保留字段来源，报错时能区分命令、`defaults` 和 `items`。

`version` 仍然指清单格式。V3 程序继续读取无版本清单和版本 2，新增选项使用版本 2。`ui_version` 指 GUI 模板所模拟的软件版本。缺省、显式关闭和清除继承值分别处理。必要时按下列顺序排查。

1. [manifest.py](../scripts/core/manifest.py) 负责读取、检查类型和转换路径。[inheritance.py](../scripts/core/inheritance.py) 决定哪些默认项继续生效。[batch.py](../scripts/batch.py) 根据目标视图检查合并结果。
2. [registry.py](../scripts/apps/registry.py) 的 `ViewSpec` 声明软件支持的视图、外围控件、字段和特殊规则。CLI 冲突和批量继承使用同一组视图限制。各应用通过 `register` 在 [catalog.py](../scripts/apps/catalog.py) 汇总。当前有 130 个软件与视图组合，共 74 种视图，另有 2 个带编辑器外框的变体。
3. [plan.py](../scripts/core/plan.py) 校验请求、选择引擎并展开 SQL 语句。[session.py](../scripts/core/session.py) 按页调用引擎，注入时钟，管理每批浏览器和每张图的页面。任一页失败会关闭相关资源，错误信息附上当时可确定的条目、语句和页码。

### 六个回归场景

| 触发条件 | 新行为 | 对应测试 |
| --- | --- | --- |
| VMware 把客户机 PNG 同时当输入和输出，或输出占用后续条目的素材 | 先登记批内输入及引用图，检查真实路径、现存文件身份和最终链接，冲突时保留原件 | [输出保护](../tests/test_output.py) |
| 指定超出 PNG 表示范围的 DPI，或编码中途失败 | 先校验 DPI，再用同目录临时文件写完单页，成功才替换目标 | [入口及保存](../tests/test_presentation.py) |
| 长文字准备分配 8748 万像素画布 | Pillow 与 GUI 共用尺寸预算，申请过大画布前终止 | [资源限制](../tests/test_limits.py) |
| 默认 `grid: true`，单项关闭 `ansi` | 保持网格。只有主动开启其他模式才会清除冲突的默认模式 | [批量继承](../tests/test_batch.py) |
| 默认 IDEA 目录树，切换到 Eclipse | 清掉原软件的目录及标签信息，显式填写的不兼容字段仍会报错 | [跨软件继承](../tests/test_batch.py) |
| 同一前缀从三页缩至一页 | 整批成功后只归档能核实来源、未修改、多出来的编号页 | [分页与归档](../tests/test_output.py) |

[output.py](../scripts/core/output.py) 管理命名、已写目标和输入保护。[artifacts.py](../scripts/core/artifacts.py) 用 `os.replace` 发布单页。后续失败时前面的成功页仍可使用。批次之间没有输出目录锁，并行任务要使用不同前缀。普通同名输出仍会被新版替换，归档只处理多出的旧分页。

分页索引位于 `${XDG_CACHE_HOME:-~/.cache}/snippet-to-image/pages-v1`，按目标路径区分。归档前核对编号、文件属性与 SHA-256，再排除当前输入和输出，旧页移至目标所在目录的 `.snippet-to-image-archive/pages-*/`。用户手改、多重硬链接、旧版无记录、缓存失效等情况保留原文件。需要恢复时先检查是否有同名新页。

### 内存与分页

[limits.py](../scripts/core/limits.py) 将单文件读取上限设为 64 MiB，单张画布上限为 6400 万像素，浏览器单边上限为 16384 像素。PNG 的 DPI 上限为 109092169，Tab 宽度上限为 1024。单张限制不等于整个进程的内存上限。解码、字体缓存和浏览器都有额外开销。

纯文本与 ANSI 日志开启 `--split-lines` 后按页创建文字片段。跨页保留解码状态，预先检查可见宽字，启用行号时先确定折行后的总行数和位数。Notebook 每页只准备所选单元格的富文本与图片。源文本和 Notebook JSON 仍整体读入，语法高亮保留上下文，表格全局测量保证各页列宽一致。

## 用软件区域代替固定坐标

先运行 `python3 -B scripts/doctor.py --preset vm` 查询模板名称、视图、可用语言和区域。界面按 `round(width / ui_scale)` 重排，截图时补偿舍入。`--ui-scale` 控制同宽窗口能放下多少内容，`--scale` 控制输出分辨率，`--dpi` 只改变元数据。

```sh
python3 -B scripts/render_snippet.py --preset vm --view summary \
  --input examples/vmware/lab.json --ui-version 17 --ui-scale 1.25 \
  --region summary --locale zh-CN \
  --annotations '[{"target":"start-button","type":"arrow","label":"启动虚拟机"},{"target":"devices"}]' \
  --output summary.png
```

![VMware 摘要局部，箭头指向启动按钮，设备列表加框](../examples/v3-summary.png)

[surfaces.py](../scripts/apps/surfaces.py) 为 28 款软件的 29 套本地模板登记区域。`--region` 和 `--annotations` 只接收已登记名称。[capture.js](../gui/components/capture.js) 在排版完成后取第一个可见匹配项，计算其与可见父容器、截取区域的交集，再叠加 SVG。标签作为文字写入。目标不可见会报错。密集标注需要检查是否互相遮挡。省略区域和标注时沿用原截图路径。

`--ui-version` 用于核对模板外观。Access 和 Windows Server 为 2019，SSMS 可选 18 和 19，Windows 客户端可选 10 和 11，Packet Tracer 为 8.2.0，eNSP 为 1.3.00.200T，Hadoop 为 3.4.2，Spark 为 3.5.7，VMware 为 17，Xshell 为 5，Jupyter 为 7，其他模板为 `default`。Access、SSMS、Windows 客户端、Windows Server、Packet Tracer、eNSP 和 Wireshark 支持中英文，Hadoop、Spark、IDEA、Eclipse 和 Jupyter 的界面标签为英文，其他模板按已登记的中文外观显示。用户输入的日志和代码保持原文。

同一份 [V3 示例清单](../examples/v3.json) 还演示了双屏 Xshell 只截右窗，以及在 Wireshark 详情区域给选中字段加框。

![Xshell 右窗格](../examples/v3-terminal.png)

![Wireshark 英文详情区与选中字段](../examples/v3-details.png)

## 怎样增加一个模板

1. 参考 [Xshell 的注册函数](../scripts/apps/xshell.py)，声明 `Template` 和 `ViewSpec`。提供默认尺寸和 `configure(plan, clock=...)`，需要分页时提供 `paginate`。用 `registry.application` 登记默认视图及别名，在 `catalog._build()` 中加入该模块。
2. 将应用限制写入该视图的 `rules` 或 `validate`。新增参数时把字段放入已有的选项组，核对旧参数缩写。新增文件路径或图片类型时同时更新输入保护。加应用时无需改浏览器启动或输出保存代码。
3. 在 `gui/` 放置离线页面、样式和脚本。页面以 `#workspace` 为边界，文本使用文本节点，媒体只取允许的本地输入。模板函数等待字体、图片与布局完成，返回提示列表。内置选择器放在 `SURFACES` 内，区域名应反映用途。
4. 用本地示例覆盖正常输入、窄窗、不可见区域、错误参数、切换软件、跨页和离线行为。将清单与预期文件名登记在 [suites.json](../tools/suites.json)。核对默认图没有无关变动，再更新使用说明与测试。

## 复测、安装与恢复

以下命令在项目根目录执行。日常安装依赖见 [SKILL.md](../SKILL.md)。同机复测可在独立的 Python 环境使用 [requirements-repro.txt](../tools/requirements-repro.txt) 固定包版本，另装 Chromium 和本机字体。版本文件不包含系统字体和浏览器二进制。

```sh
python3 -B scripts/doctor.py --gui --list --json
python3 -B tools/ci.py
python3 -B tools/verify.py --baseline examples --strict-bytes
python3 -B tools/benchmark.py --memory --lines 10000 --rows 1000 --gui-count 4
```

- `doctor.py` 检查包、Fontconfig、拉丁字母、中文和竖线的字体。`--gui` 检查模板入口并用 Chromium 实际渲染一张 Xshell 局部图。仅列举预设可用 `--list`，查询安装版本用 `--version`。
- [ci.py](../tools/ci.py) 执行浏览器自检和全套单元测试，默认跳过也算失败。指定 `--baseline examples --strict-bytes` 可在同一条命令内追加样图检查。未配置远程任务或发布动作。
- [verify.py](../tools/verify.py) 在临时目录复制原料，每份清单独立出图。核对文件集合、像素和 300 DPI，`--strict-bytes` 追加编码字节核验。用 `--suite v3` 单独查新图，`--skill` 指向待验安装目录，`--report` 指定报告目录。`report.json` 记录单图结果，像素差异图用黄、红、青区分变化、移除和新增。跨主机复测先比字体、浏览器版本和像素，再判断差异来源。

### 安装与回退

```sh
target="$HOME/.config/opencode/skills/snippet-to-image"
python3 -B tools/install.py --target "$target"
python3 -B tools/install.py --target "$target" --apply
python3 -B tools/install.py --target "$target" --check
python3 -B tools/verify.py --skill "$target" --baseline examples --strict-bytes
```

[install.py](../tools/install.py) 默认预演。升级前已有独立旧副本时，加 `--expect "$old_copy"` 校验当前安装与预期一致。实际升级会先保存旧版，备份路径由命令打印。工作区保留测试、样图和开发工具，全局只安装脚本、模板、依赖清单和使用说明。

安装器以 `0700` 创建暂存目录，复制完成后从子目录到父目录恢复普通权限位和时间。切换安装目录前，再与原目标的目录权限取交集，避免放宽已有权限。`--check` 和 `--expect` 核对目录结构及文件内容。仅目录权限或时间变化时，安装器会跳过更新，需另行核实元数据。

回退时把 `backup` 设为上一次安装打印的备份目录。先用 `python3 -B tools/install.py --target "$target" --restore "$backup"` 预演，核对路径后加 `--apply`。回退也会备份当前安装。恢复后用 `python3 -B "$target/scripts/doctor.py" --version` 检查支持自检的版本，旧版可直接对比运行文件。

## 3.7.0 本机实测

`python3 -B tools/ci.py` 退出码为 0。Chromium 159.0.8154.6 自检识别 29 套模板，449 项测试全部通过，无跳过。其中 [11 项 Access 输入测试](../tests/test_access.py)和 [8 项离线浏览器测试](../tests/test_workspace_gui.py)覆盖 7 个视图。对照 3.6.0 检查的 489 种长参数和缩写仍指向原参数。

独立安装版逐条运行了[使用说明](../references/renderer-selection.md#microsoft-access-2019)中的七条命令，输出的 PNG 均可解码。[图册](access.md)中的 34 张图片与清单逐一对应。另用 640 像素宽的英文窗口检查 16 种页面组合。50 次渲染均未发现工作区横向溢出或外部请求，38 个登记区域都能截取。按样例的 12 条成绩记录独立复算，去掉两条空成绩后，计算机网络和数据库原理的平均分分别为 `90.20` 和 `89.90`。

本机全局版通过 MDB Tools 只读两个内容相同的中文测试库，分别为 `.mdb` 和 `.accdb`。数据表、表设计、关系图、窗体和报表五组局部截图逐对比较，文件字节完全一致。核对了自动编号、复合主键、一对多关系、是非字段、小数和空值，出图前后两个源文件的 SHA-256 各自保持不变。另用空表检查 `--region grid`，截图只保留表头。测试未启动 Windows 版 Access，窗体和报表按记录源重绘。

另用 Jackcess 的 [Access 2000](https://github.com/jahlborn/jackcess/blob/master/src/test/data/V2000/queryTestV2000.mdb) 和 [Access 2010](https://github.com/jahlborn/jackcess/blob/master/src/test/data/V2010/queryTestV2010.accdb) 测试库检查保存的查询。两个库各列出 9 个查询，MDB Tools 导出的 `SelectQuery` 文本相同。独立版读取前者，全局版读取后者，`--region sql` 生成的 PNG 逐字节一致。测试只读取定义，没有执行查询。

独立安装版重建 21 份清单的 250 张 PNG，[逐图核验报告](verification-v3.7.json)显示尺寸、300 DPI 元数据、像素和文件字节均与参照图一致。原有 20 份清单的 216 张图沿用 3.6.0 的基准，本次增加 34 张 Access 样图。独立安装目录和全局安装目录均通过 `tools/install.py --check`。忽略 Python 字节码缓存后，全局备份与升级前的副本一致。

## 3.6.0 本机实测

`python3 -B tools/ci.py` 退出码为 0。Chromium 159.0.8154.6 自检识别 28 套模板，430 项测试全部通过，无跳过。新增的 [12 项 SSMS 输入测试](../tests/test_ssms.py)、[12 项执行计划测试](../tests/test_showplan.py)和 [7 项离线浏览器测试](../tests/test_workspace_gui.py)覆盖 13 个视图。3.5.0 可识别的 465 种命令行拼写及缩写仍指向原参数。

独立安装版逐条运行了[使用说明](../references/renderer-selection.md#sql-server-management-studio)中的六条命令，生成的 PNG 均可解码。按[成绩库图册](ssms.md)重建 42 张示例，再用 SSMS 18 和 19 的英文最小窗口分别检查 21 种页面组合。84 次渲染均未发现工作区横向溢出或外部请求，36 个登记区域均可截取。演示数据来自本地样例，未连接 SQL Server 或执行脚本。

用全局版分别渲染[查询全文](../examples/ssms/query.sql)和[存储过程脚本](../examples/ssms/procedure.sql)。前者的两个结果集与图册中的查询图逐字节相同，后者按第 13 行的 `GO` 生成两张不同的图。另从[录入脚本](../examples/ssms/insert.sql)提取 8 行演示数据，与学生名单、明细和汇总表交叉核对。数据库原理和计算机网络分别有 4 个和 3 个非空成绩，平均分都为 `90.00`，最高分分别为 `96.00` 和 `94.00`。

独立安装版和本机全局版各运行 20 份清单，生成的[逐图核验报告](verification-v3.6.json)完全相同。216 张 PNG 的尺寸、300 DPI 元数据、像素和文件字节均与参照图一致，其中 174 张沿用 3.5.0 的原图，42 张为本次核对过的 SSMS 样图。两个安装目录均通过 `tools/install.py --check`。忽略 Python 字节码缓存后，全局升级备份与升级前的副本一致。

## 3.5.0 本机实测

`python3 -B tools/ci.py` 退出码为 0。Chromium 159.0.8154.6 自检识别 27 套模板，399 项测试全部通过，无跳过。[10 项客户端输入测试](../tests/test_windows_client.py)和 [8 项离线浏览器测试](../tests/test_workspace_gui.py)覆盖 17 个视图。其中一项直接对照服务器快照，核对 `PC-101` 的 DHCP 租约、网卡地址、网关、DNS 和映射盘路径。

独立安装版逐条执行了[使用说明](../references/renderer-selection.md#windows-10-和-11)中的六条命令，生成的图片均可解码。另用[37 张示例](windows-client.md)的原始设置和 Windows 10、11 的英文最小窗口各 33 种页面检查布局。103 次渲染均未发现工作区横向溢出或外部请求，49 个登记区域均成功截取。测试使用本地示例数据，未操作真实客户端或域控制器。

独立安装版和本机全局版各运行 19 份清单，两个版本的[逐图核验报告](verification-v3.5.json)完全相同。全部 174 张 PNG 的尺寸、300 DPI 元数据、像素和文件字节均与参照图一致。其中 137 张使用 3.4.0 的原图，37 张使用本次核对过的客户端样图。全局安装文件与工作区一致。忽略 Python 字节码缓存后，升级备份也与升级前的副本一致。

## 3.4.0 本机实测

`python3 -B tools/ci.py` 退出码为 0。Chromium 159.0.8154.6 自检识别 26 套模板，381 项测试全部通过，无跳过。新增的 [9 项输入测试](../tests/test_windows_server.py)和 [6 项离线浏览器测试](../tests/test_workspace_gui.py)覆盖 Windows Server 的九个视图，检查了中英文界面、窄窗、跨页选中项、事件消息、双网卡和共享权限。3.3.0 可识别的 462 个命令行拼写及缩写仍指向原参数。

独立安装版已逐条运行[使用说明](../references/renderer-selection.md#windows-server-2019)中的五条示例命令，分别生成角色向导、DNS 记录区、DHCP 选项、IIS 网站绑定表和事件列表。用十九个示例逐一截取了全部 35 个登记区域，得到的 PNG 均可解码。用原始设置和英文最小窗口各绘制一轮，38 个页面均未出现工作区横向溢出。所有数据来自演示配置和日志，未连接或更改实际服务器。

独立安装版和本机全局版分别运行 18 份清单，生成的两份[逐图核验报告](verification-v3.4.json)完全相同。137 张 PNG 的尺寸、300 DPI 元数据、像素和文件字节均与参照图一致，其中 118 张沿用 3.3.0 的原图，19 张为本次核对的 Windows Server 样图。全局安装文件与工作区一致，忽略 Python 字节码缓存后，升级备份与升级前的副本一致。

## 3.3.0 本机实测

`python3 -B tools/ci.py` 退出码为 0。Chromium 159.0.8154.6 自检覆盖 25 套模板，366 项测试全部通过，无跳过。新增的 [8 项输入测试](../tests/test_packet_tracer.py)和 [5 项离线浏览器测试](../tests/test_workspace_gui.py)覆盖 7 种 Packet Tracer 视图，检查了原生工程读取、按需加载依赖、两端独立状态、双栈地址、末屏框选、中英文界面和 480 像素窄窗。

七份 `packet-compose` 规划都能解析。另用该工具生成两份 `.pkt`，用独立安装版回读并截取局部。`basic-lan` 的 Peer 地址为 `192.168.47.12/24`，网关为 `192.168.47.1`。`wireless` 的 AP 地址池从 `192.168.71.100` 到 `192.168.71.119`，共 20 个地址。界面参照 Windows 实拍图绘制，本次未启动 Packet Tracer 或测试连通性。

独立安装版和本机全局版各运行 17 份清单，两份[逐图核验报告](verification-v3.3.json)完全相同。全部 118 张 PNG 的尺寸、300 DPI 元数据、像素和文件字节均与参照图一致。其中 107 张沿用 3.2.0 的原图，另有 11 张逐张核对过的 Packet Tracer 样图。全局安装文件与工作区一致，升级备份与原安装副本仅相差 Python 字节码缓存目录。

## 3.2.0 本机实测

`python3 -B tools/ci.py` 退出码为 0。浏览器自检覆盖 24 套模板入口，353 项测试全部通过，无跳过。本版共有 83 个公开渲染选项，新增 `--icon-color` 和 `--show-ports`，选中设备复用 `--node`。3.1.0 的 444 种长选项和唯一缩写仍指向原参数，包括 `--i` 和 `--sh`。

[工程解析测试](../tests/test_ensp.py)对照了同一校园网的 `.topo` 和 JSON，检查设备坐标、链路端点、地址与接口编号。[浏览器测试](../tests/test_workspace_gui.py)检查五种界面的布局、窄窗口、双语标签、并行链路、末屏和离线显示。

另用 `ensp-compose` 的机型表逐项比对 38 种机型的 260 个接口编号，结果一致。八份规划样例均能读取，最大的一份包含 30 台设备。另一个已保存的 Windows 工程包含 9 台设备和 11 条链路，逐一核对了 22 个端点。以上检查针对本地文件与渲染结果，未启动 Windows 设备或测试网络连通性。

独立安装版和本机全局版各运行 16 份清单，两份[逐图核验报告](verification-v3.2.json)完全相同。参照图由 3.1.0 留存的 98 张 PNG 和逐张检查过的 9 张 eNSP 样图组成。107 张图的尺寸、300 DPI 元数据、像素和文件字节均与参照图相符。全局安装文件与工作区一致，升级前的备份已与原安装副本核对。

## 3.1.0 本机实测

`python3 -B tools/ci.py` 退出码为 0，341 项测试全部通过，无跳过。新版公开 81 个渲染选项，新增 `--node`、`--job-id`、`--stage-id` 和 `--query-id`。与 3.0.0 逐项对照，原有 422 种选项及唯一缩写仍指向原参数。

[快照测试](../tests/test_bigdata.py)覆盖容量汇总、ID 0、重复 ID、缺失引用和环路等条件。[离线浏览器测试](../tests/test_workspace_gui.py)覆盖十个页面、480 像素窄窗、隐藏导航、节点选择与图表。额外实测了卷表和作业依赖图的局部截图及标注。

独立安装版和本机全局版分别运行 15 份清单。参照图包括升级前留存的 88 张 PNG，以及逐张检查过的 10 张 Hadoop 和 Spark 样图。两份[逐图核验报告](verification-v3.1.json)完全一致，98 张图的尺寸、300 DPI 元数据、像素和文件字节都与参照图相符。全局安装文件与工作区一致，升级前的备份已与原安装副本核对。

## 3.0.0 本机实测

测试主机为 macOS arm64，Python 3.14.10、Pillow 13.0.0、Playwright 1.65.2、Chromium 159.0.8154.6。字体自检为 Menlo、Sarasa Mono SC。3.0.0 共 77 个公开渲染选项。逐个核对旧版可识别的 392 种参数和唯一缩写，均指向原选项。6 组包含回车、退格、宽字覆盖、行号和跨页颜色的额外日志共 22 张 PNG，逐字节相同。

### 图像回归与发布核对

`python3 -B tools/ci.py` 退出码为 0。自检加载了 21 套模板的入口信息，并用 Chromium 离线输出 600 × 19 的终端图。327 项测试在 68.870 秒内通过，无跳过或警告。

| 对照项 | 方法 | 结果 |
| --- | --- | --- |
| 旧图 | 用迁移前保存的 PNG 做基线。逐一核实仓库旧图的文件内容 | 13 份清单、85 张原图无改动 |
| 新图 | 核对按钮边界、局部裁切、双屏分界和选中字段 | VMware 1044 × 689、Xshell 404 × 122、Wireshark 1280 × 362 |
| 干净安装 | 在空目录安装，用该目录的入口逐份重建 | 14 份清单、88 张图，全部符合预期 |
| 全局安装 | 用全局入口再次渲染，核对两份比较报告 | 88 张均为 300 DPI，像素差、字节差、缺失图和多余图均为 0 |
| 回退 | 用旧安装的临时副本完成升级、检查和恢复 | 恢复后的运行文件与旧版相同，35 个目录的普通权限和纳秒级修改时间均一致。全局正式安装另有备份 |

[逐图核验结果](verification-v3.json) 保存了清单名、预期和实际尺寸、DPI、像素差与字节比较结果。独立和全局报告完全相同，只保存一份。PNG 的物理分辨率按每米整数像素编码，所以标称 300 DPI 的图可能读回 299.9994。原有 6 张未列入清单的参考图没有计入回归数量。

### 性能与取舍

在同一台机器交错运行旧版和 V3，各测三轮。表中分别取耗时和内存的中位数，箭头左侧是旧版，右侧是 V3。[六次运行的原始记录](benchmark-v3.json)包含每组输出数量和字节数。计时从启动命令到进程退出，包含写图，排除准备输入和验图。峰值取 macOS `wait4` 返回的最大驻留集，按 MiB 换算。该值未汇总 Chromium 子进程的内存。

| 输入 | 产物 | 耗时（秒） | 峰值（MiB） |
| --- | --- | --- | --- |
| 一万行日志 | 200 页 | 7.041 → 7.361 | 108.5 → 103.9 |
| 一千条记录 | 20 页 | 1.034 → 1.127 | 53.9 → 55.8 |
| Xshell 双屏 | 4 张 | 6.691 → 6.104 | 138.5 → 138.4 |

本次采样中，万行日志峰值内存下降约 4.3%，耗时增加约 4.6%。千行表格耗时增加约 8.9%，峰值内存增加约 3.5%。双屏图耗时减少约 8.8%，峰值内存基本持平。三轮样本只用于观察本机变化，尚不足以把差异归因到某个步骤。后续优化应在相同字体、负载和输出内容下重复取样，保留逐页比对。
