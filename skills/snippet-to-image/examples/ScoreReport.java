import java.util.Locale;

public class ScoreReport {
    public static void main(String[] args) {
        double[] scores = {96.5, 87.0, 100.0, 73.5};
        double sum = 0;

        for (double score : scores) {
            sum += score;
            System.out.printf(Locale.ROOT, "成绩  %.2f%n", score);
        }
        double average = sum / scores.length;
        System.out.printf(Locale.ROOT, "平均分  %.2f%n", average);
    }
}
