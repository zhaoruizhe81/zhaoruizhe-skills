SELECT 学生.学号, 学生.姓名, 考试成绩.分数
FROM 学生 INNER JOIN 考试成绩 ON 学生.学号 = 考试成绩.学生编号
WHERE 考试成绩.课程代码 = 'DB01' AND 考试成绩.分数 >= 90
ORDER BY 考试成绩.分数 DESC;
