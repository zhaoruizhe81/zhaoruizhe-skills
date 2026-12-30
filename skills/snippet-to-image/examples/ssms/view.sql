CREATE OR ALTER VIEW dbo.v_Transcript
AS
    SELECT s.StudentID, s.StudentName, s.ClassName,
           c.CourseID, c.CourseName, g.Term, g.Score
    FROM dbo.Student AS s
    INNER JOIN dbo.Grade AS g ON g.StudentID = s.StudentID
    INNER JOIN dbo.Course AS c ON c.CourseID = g.CourseID;
GO
