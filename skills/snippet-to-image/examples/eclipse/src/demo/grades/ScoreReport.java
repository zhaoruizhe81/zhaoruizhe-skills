package demo.grades;

import java.util.Locale;

public class ScoreReport {
    private static final double PASS = 60.0;

    public static void main(String[] args) {
        double[] scores = {96.5, 87.0, 100.0, 73.5};
        double sum = 0;

        // Print one line for each score.
        for (double score : scores) {
            sum += score;
            System.out.printf(Locale.ROOT, "Score: %.2f (%s)%n",
                    score, score >= PASS ? "Pass" : "Fail");
        }
        double average = sum / scores.length;
        System.out.printf(Locale.ROOT, "Average: %.2f%n", average);
    }
}
