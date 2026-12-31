# Microsoft Access 2019 样图

这组 34 张静态图用一份[教学管理目录](../examples/access/school.json)串起 6 名学生、2 门课和 12 条成绩记录。两条缺考记录保留空值。点击图片可看原尺寸。

在项目根目录运行 `python3 -B scripts/render_snippet.py --batch examples/access.json` 可重新生成全部图片。[出图清单](../examples/access.json)给出了每张图的视图、当前对象、选区和输出名。替换成自己的 CSV、JSON、`.mdb` 或 `.accdb` 时，请参阅[输入格式和命令示例](../references/renderer-selection.md#microsoft-access-2019)。

## 浏览对象和记录

左侧有 3 张表、3 个查询、2 个窗体和 2 个报表。学生表里选中的是第 2 条记录的姓名。成绩表中，学号 1006 的两门成绩均为空。

| 所有 Access 对象 | 单独截取导航窗格 |
|---|---|
| ![数据库工作区](../examples/access-explorer.png) | ![选中按班级查成绩](../examples/access-navigation.png) |
| 学生表与打开的文档标签 | 考试成绩表与空成绩 |
| ![选中张一帆](../examples/access-students.png) | ![定位到第 11 行第 3 列](../examples/access-grades.png) |

`--region grid` 保留课程表的表头和两条记录。

![课程数据表](../examples/access-grid.png)

## 设计字段和表关系

学生表用自动编号的学号作主键。考试成绩表将学生编号和课程代码组合成主键，同一名学生可以有多门课程的记录。分数的有效性规则为 `Between 0 And 100`。

做实验报告时，可以只截取“编辑关系”对话框，用红框标出“实施参照完整性”。

```sh
python3 scripts/render_snippet.py --preset access --catalog-file examples/access/school.json \
  --view relationships --panel edit --region relation \
  --annotations '[{"target":"integrity"}]' --output relation.png
```

| 学生表设计 | 考试成绩表的复合主键 |
|---|---|
| ![自动编号](../examples/access-designer.png) | ![学生编号和课程代码](../examples/access-key.png) |
| 分数字段的常规属性 | 班级字段的查阅属性 |
| ![有效性规则和提示文字](../examples/access-validation.png) | ![班级值列表](../examples/access-lookup.png) |
| 关系工具和导航窗格 | 单独展示两条一对多关系 |
| ![学生、考试成绩和课程](../examples/access-relationships.png) | ![选中课程表](../examples/access-diagram.png) |
| 编辑学号与学生编号的关系 | 单独展示课程代码的参照完整性 |
| ![编辑关系](../examples/access-edit.png) | ![课程关系设置](../examples/access-integrity.png) |

## 按班级查询，再按课程汇总

“按班级查成绩”使用班级字段筛选，结果只显示学号、姓名、课程名称和分数。“课程平均分”分别统计两门课程的 5 条非空成绩。设计网格、SQL 和查询结果来自演示数据，渲染过程中不执行查询。

![参数查询设计与三张表的连接](../examples/access-query.png)

| 查询设计网格 | 输入班级参数 |
|---|---|
| ![条件列不显示在结果中](../examples/access-qbe.png) | ![计算机 1 班](../examples/access-parameter.png) |
| SQL 视图的选中行 | 计算机 1 班的 6 条成绩 |
| ![选中连接与筛选条件](../examples/access-sql.png) | ![按班级查成绩](../examples/access-result.png) |
| 分组、平均值与计数 | 课程平均分和参考人次 |
| ![汇总查询设计](../examples/access-aggregate.png) | ![两门课的平均分与总计行](../examples/access-totals.png) |
| 英文版展示[优秀名单 SQL](../examples/access/honors.sql) | 从[已导出的 CSV](../examples/access/honors.csv)读取名单 |
| ![数据库原理成绩至少 90 分](../examples/access-sql-en.png) | ![三条记录按分数降序](../examples/access-honors.png) |

## 切换学生档案与子窗体

`--record 2` 显示学号 1002 的张一帆。下方的子窗体按学号联动，数据库原理 88 分，计算机网络 94 分。换到第 5 条记录，两门成绩随周明悦的学号切换为 96 分和 92 分。

| 张一帆的学生档案 | 周明悦的考试成绩子窗体 |
|---|---|
| ![主窗体和子窗体](../examples/access-form.png) | ![仅显示学号 1005 的成绩](../examples/access-subform.png) |
| 窗体设计视图 | 布局视图 |
| ![窗体的节和控件](../examples/access-form-design.png) | ![使用第 3 条记录调整布局](../examples/access-form-layout.png) |
| 课程名称的属性表 | 英文版课程信息窗体 |
| ![控件属性](../examples/access-control.png) | ![计算机网络](../examples/access-course.png) |

## 预览和设计报表

班级成绩单按班级分组。缺考学生保留在名册中，两个成绩单元格留空。课程成绩汇总显示两门课合计 10 人次。

| 打印预览 | 只截取纸张 |
|---|---|
| ![班级成绩单](../examples/access-report.png) | ![按班级分组的报表页](../examples/access-page.png) |
| 设计视图 | 布局视图 |
| ![报表的节和字段](../examples/access-report-design.png) | ![带实际示例行的布局](../examples/access-report-layout.png) |
| 课程成绩汇总 | 英文版打印预览 |
| ![平均分与参考人数](../examples/access-summary.png) | ![课程成绩汇总英文界面](../examples/access-report-en.png) |
