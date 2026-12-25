SELECT id, 姓名, 班级, 课程, 成绩, 备注
FROM scores
WHERE 课程 = '数据库原理'
ORDER BY id;

SELECT 班级, COUNT(*) AS 人数, AVG(成绩) AS 平均分
FROM scores
WHERE 课程 = '数据库原理'
GROUP BY 班级;
