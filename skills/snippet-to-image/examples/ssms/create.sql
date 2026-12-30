USE GradeBook;
GO

CREATE TABLE dbo.Grade (
    StudentID int NOT NULL,
    CourseID  char(4) NOT NULL,
    Score     decimal(5, 2) NULL,
    Term      char(6) NOT NULL,
    CONSTRAINT PK_Grade PRIMARY KEY (StudentID, CourseID, Term),
    CONSTRAINT FK_Grade_Student FOREIGN KEY (StudentID)
        REFERENCES dbo.Student (StudentID),
    CONSTRAINT FK_Grade_Course FOREIGN KEY (CourseID)
        REFERENCES dbo.Course (CourseID),
    CONSTRAINT CK_Grade_Score CHECK (Score BETWEEN 0 AND 100)
);
GO
