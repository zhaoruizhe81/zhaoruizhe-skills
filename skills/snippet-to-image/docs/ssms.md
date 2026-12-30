# SQL Server Management Studio 18 和 19 样图

这组插图用同一份[成绩库目录](../examples/ssms/gradebook.json)，展示从连接实例、建表到查询、权限和备份的 42 个画面。所有记录、消息和计划都是教学示例。渲染器只读本地文件，未连接数据库或执行 SQL。

在项目根目录运行 `python3 -B scripts/render_snippet.py --batch examples/ssms.json` 可重建全部图片。要替换某一步的内容，按文件名在[出图清单](../examples/ssms.json)中找到对应项，修改它的 `input`、`result` 或 `text`。字段、命令和局部截图见[使用说明](../references/renderer-selection.md#sql-server-management-studio)。点击图片可看原尺寸。

## 连接实例，建立 GradeBook

| Windows 身份验证 | SQL Server 身份验证（SSMS 18） |
| --- | --- |
| ![Windows 身份验证](../examples/ssms-connect.png) | ![SQL Server 身份验证](../examples/ssms-sql-login.png) |
| 新建数据库 | 数据文件和日志文件 |
| ![常规页](../examples/ssms-database.png) | ![文件大小和增长](../examples/ssms-files.png) |
| 排序规则和恢复模式 | 对象资源管理器展开学生表 |
| ![数据库选项](../examples/ssms-options.png) | ![对象树](../examples/ssms-explorer.png) |

## 设计学生表和成绩表

`StudentID` 在学生表是从 1001 开始的标识列。在成绩表中，它和课程号、学期组成联合主键，同时引用学生表。`Score` 允许空值，未录入的成绩不会计入平均分。[成绩表定义](../examples/ssms/create.sql)列出了主键、外键和分数范围约束。

| 学生表设计器 | 标识种子和增量 |
| --- | --- |
| ![学生表](../examples/ssms-designer.png) | ![标识列](../examples/ssms-identity.png) |
| 成绩列属性 | 对象树中的主键和外键 |
| ![成绩表](../examples/ssms-grade.png) | ![学生编号](../examples/ssms-tree-column.png) |
| 建表脚本 | 插入记录和影响行数 |
| ![创建表](../examples/ssms-create.png) | ![插入记录](../examples/ssms-insert.png) |
| 中文关系图 | 英文关系图局部 |
| ![Grade 的两个外键](../examples/ssms-diagram.png) | ![GradeAudit 和其他表](../examples/ssms-relations.png) |

## 查询、录入与统计

[成绩查询](../examples/ssms/query.sql)的第一个结果集列出五名学生，其中一人成绩为空。第二个结果集按课程统计，数据库原理有四个有效成绩，计算机网络有三个，两门课程的平均分均为 `90.00`。蓝色单元格由 `active_result` 和 `select_cell` 指定。

![多标签查询窗口、成绩明细与汇总](../examples/ssms-query.png)

| 编辑前 200 行 | 选择前 1000 行 |
| --- | --- |
| ![编辑数据](../examples/ssms-edit.png) | ![查看数据](../examples/ssms-top.png) |
| 查询选区和结果 | 只截统计语句 |
| ![明细查询](../examples/ssms-highlight.png) | ![编辑区](../examples/ssms-editor.png) |
| 明细中的 NULL | 汇总表和选中单元格 |
| ![结果](../examples/ssms-results.png) | ![活动表格](../examples/ssms-grid.png) |
| SSMS 18 英文查询窗口 | 单独截取两个结果集 |
| ![SSMS 18](../examples/ssms18-query.png) | ![多个结果集](../examples/ssms-multiple.png) |

## 视图、存储过程和触发器

[成绩视图](../examples/ssms/view.sql)关联学生、课程和成绩。[存储过程](../examples/ssms/procedure.sql)按学号查询，[触发器](../examples/ssms/trigger.sql)将分数变化写入审计表。尝试把成绩改为 105 的示例引用了[约束错误消息](../examples/ssms/error.txt)。

| 创建成绩视图 | 调用存储过程及返回记录 |
| --- | --- |
| ![成绩视图](../examples/ssms-view.png) | ![查询个人成绩](../examples/ssms-procedure.png) |
| 对象树定位存储过程 | 对象树定位触发器 |
| ![存储过程](../examples/ssms-tree-procedure.png) | ![触发器](../examples/ssms-tree-trigger.png) |
| 更新触发器 | 插入消息 |
| ![更新审计](../examples/ssms-trigger.png) | ![影响行数](../examples/ssms-affected.png) |
| 违反分数约束的更新 | 错误详情 |
| ![查询和错误](../examples/ssms-constraint.png) | ![错误消息](../examples/ssms-error.png) |

## 执行计划

左图取自[算子树 JSON](../examples/ssms/plan.json)，右图取自[ShowPlan XML](../examples/ssms/lookup.sqlplan)。图中百分比来自计划数据，不能据此推断实测耗时。

| 哈希匹配、扫描和查找 | 英文索引查找 |
| --- | --- |
| ![连接计划](../examples/ssms-plan.png) | ![索引查找](../examples/ssms-seek.png) |

## 登录名、角色和对象权限

`report_reader` 对应同名数据库用户。服务器角色和数据库角色分开显示。最后一张图的权限对象为成绩视图 `dbo.v_Transcript`。

| 服务器登录名 | 数据库用户 |
| --- | --- |
| ![登录名](../examples/ssms-login.png) | ![用户](../examples/ssms-user.png) |
| 服务器角色 | 数据库角色成员身份 |
| ![服务器角色](../examples/ssms-roles.png) | ![数据库角色](../examples/ssms-membership.png) |

![视图的授予和拒绝权限](../examples/ssms-permissions.png)

## 备份和还原

备份源为 `GradeBook`，还原目标为 `GradeBook_Review`。路径和备份集均来自示例目录，绘图无需 `.bak` 文件。

| 完整备份 | 差异备份 |
| --- | --- |
| ![完整备份](../examples/ssms-backup.png) | ![差异备份](../examples/ssms-differential.png) |
| 还原到新库 | 所选备份集 |
| ![还原](../examples/ssms-restore.png) | ![备份集](../examples/ssms-sets.png) |
