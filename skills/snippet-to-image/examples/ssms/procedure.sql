CREATE OR ALTER PROCEDURE dbo.usp_StudentGrades
    @StudentID int,
    @Term char(6)
AS
BEGIN
    SET NOCOUNT ON;

    SELECT StudentID, StudentName, CourseName, Score
    FROM dbo.v_Transcript
    WHERE StudentID = @StudentID AND Term = @Term
    ORDER BY CourseID;
END;
GO

EXEC dbo.usp_StudentGrades @StudentID = 1001, @Term = '2026-1';
