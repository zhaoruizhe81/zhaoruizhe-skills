-- 数据库原理 · 成绩明细
SELECT StudentID AS 学号, StudentName AS 姓名, ClassName AS 班级,
       CourseName AS 课程, Score AS 成绩
FROM dbo.v_Transcript
WHERE Term = '2026-1' AND CourseID = 'DB01'
ORDER BY Score DESC;

-- 各课程已录入的成绩统计
SELECT CourseName AS 课程, COUNT(Score) AS 已录入,
       CAST(AVG(Score) AS decimal(5, 2)) AS 平均分, MAX(Score) AS 最高分
FROM dbo.v_Transcript
WHERE Term = '2026-1'
GROUP BY CourseName
ORDER BY 课程;
