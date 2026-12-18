package com.intelliwatt;

import java.util.Arrays;

/**
 * Robust anomaly scoring with the median absolute deviation (MAD), as in Section 7.8 / Listing G.2 of the report.
 * Same rules as {@code ml-service/intelliwatt_ml/anomaly.py}, so the backend and the offline method agree:
 * <ul>
 *   <li>per feature: median m, MAD = median(|x - m|), robust scale s = MAD / 0.6745</li>
 *   <li>if the MAD is ~0, fall back to the population standard deviation, and if that is ~0 too, to 1.0</li>
 *   <li>robust z = |x - m| / s; a sample's score is the largest z over its features</li>
 *   <li>threshold = max(3.0, 95th percentile of the window's own scores, leaving out samples already flagged)</li>
 * </ul>
 * Pure functions with no Spring or database code, so they can be unit tested directly.
 */
public final class MadScorer {
    public static final double MAD_TO_SIGMA = 0.6745;
    public static final double EPS = 1e-6;
    public static final double MIN_THRESHOLD = 3.0;
    public static final double THRESHOLD_PERCENTILE = 95.0;

    private MadScorer() {}

    /** Median and robust scale of one feature. */
    public record Baseline(double median, double scale) {
        public double z(double x) { return Math.abs(x - median) / scale; }
    }

    /** Score of one sample against a fitted window. */
    public record Score(double z, int leadingFeature, double threshold) {
        public boolean anomalous() { return z > threshold; }
    }

    public static Baseline baseline(double[] values) {
        double m = median(values);
        double[] dev = new double[values.length];
        for (int i = 0; i < values.length; i++) dev[i] = Math.abs(values[i] - m);
        double mad = median(dev);
        double scale = mad > EPS ? mad / MAD_TO_SIGMA : std(values);
        return new Baseline(m, scale > EPS ? scale : 1.0);
    }

    /** Robust z-scores of a 1-D series (the report's Table 7.3 worked example). */
    public static double[] robustZ(double[] values) {
        Baseline b = baseline(values);
        double[] z = new double[values.length];
        for (int i = 0; i < values.length; i++) z[i] = b.z(values[i]);
        return z;
    }

    /**
     * Score {@code sample} against {@code window}. {@code window[f]} holds the recent history of feature f and
     * {@code sample[f]} is the new value. The sample must not be part of the window, so a spike cannot hide itself.
     */
    public static Score score(double[][] window, double[] sample) {
        return score(window, sample, null);
    }

    /**
     * As {@link #score(double[][], double[])}, but window samples marked in {@code excludeFromThreshold} (samples
     * that were themselves flagged) are left out of the 95th-percentile threshold. They still count towards the
     * median and MAD, which are robust to them. Without this, a few recent spikes would push the threshold up and
     * hide the next anomaly.
     */
    public static Score score(double[][] window, double[] sample, boolean[] excludeFromThreshold) {
        int features = window.length, n = window[0].length;
        Baseline[] b = new Baseline[features];
        for (int f = 0; f < features; f++) b[f] = baseline(window[f]);
        double[] fitted = new double[n];
        int kept = 0;
        for (int i = 0; i < n; i++) {
            if (excludeFromThreshold != null && excludeFromThreshold[i]) continue;
            double best = 0;
            for (int f = 0; f < features; f++) best = Math.max(best, b[f].z(window[f][i]));
            fitted[kept++] = best;
        }
        double p95 = kept == 0 ? 0 : percentile(Arrays.copyOf(fitted, kept), THRESHOLD_PERCENTILE);
        double threshold = Math.max(MIN_THRESHOLD, p95);
        double z = -1;
        int lead = 0;
        for (int f = 0; f < features; f++) {
            double zf = b[f].z(sample[f]);
            if (zf > z) { z = zf; lead = f; }
        }
        return new Score(z, lead, threshold);
    }

    static double median(double[] values) {
        double[] s = values.clone();
        Arrays.sort(s);
        int n = s.length;
        return n % 2 == 1 ? s[n / 2] : (s[n / 2 - 1] + s[n / 2]) / 2.0;
    }

    /** Population standard deviation (numpy's default, ddof = 0). */
    static double std(double[] values) {
        double mean = 0;
        for (double v : values) mean += v;
        mean /= values.length;
        double ss = 0;
        for (double v : values) ss += (v - mean) * (v - mean);
        return Math.sqrt(ss / values.length);
    }

    /** Percentile with linear interpolation (numpy's default method). */
    static double percentile(double[] values, double p) {
        double[] s = values.clone();
        Arrays.sort(s);
        double rank = p / 100.0 * (s.length - 1);
        int lo = (int) Math.floor(rank), hi = (int) Math.ceil(rank);
        return s[lo] + (s[hi] - s[lo]) * (rank - lo);
    }
}
