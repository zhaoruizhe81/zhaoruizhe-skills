CREATE OR ALTER TRIGGER dbo.tr_Grade_Update
ON dbo.Grade
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF NOT UPDATE(Score) RETURN;

    INSERT dbo.GradeAudit (StudentID, CourseID, Term, OldScore, NewScore)
    SELECT i.StudentID, i.CourseID, i.Term, d.Score, i.Score
    FROM inserted AS i
    INNER JOIN deleted AS d ON d.StudentID = i.StudentID
        AND d.CourseID = i.CourseID AND d.Term = i.Term
    WHERE EXISTS (SELECT i.Score EXCEPT SELECT d.Score);
END;
GO
