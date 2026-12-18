package com.intelliwatt;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.*;

/** The Java scorer must agree with the report and with ml-service/intelliwatt_ml/anomaly.py. */
class MadScorerTest {

    @Test void robustZMatchesReportTable73() {
        double[] z = MadScorer.robustZ(new double[]{10, 12, 11, 13, 50});
        assertEquals(25.63, z[4], 0.01);
        assertEquals(1.35, z[0], 0.01);
    }

    @Test void percentileUsesLinearInterpolationLikeNumpy() {
        assertEquals(3.85, MadScorer.percentile(new double[]{4, 1, 3, 2}, 95), 1e-9);
        assertEquals(2.5, MadScorer.median(new double[]{4, 1, 3, 2}), 1e-9);
    }

    @Test void constantFeatureFallsBackToUnitScale() {
        MadScorer.Baseline b = MadScorer.baseline(new double[]{230, 230, 230, 230});
        assertEquals(1.0, b.scale(), 1e-12);
        assertEquals(0.0, b.z(230), 1e-12);
    }

    @Test void zeroMadFallsBackToStandardDeviation() {
        // more than half the values equal the median, so MAD = 0, but the series is not constant
        double[] v = {5, 5, 5, 5, 5, 900, 900};
        assertEquals(MadScorer.std(v), MadScorer.baseline(v).scale(), 1e-12);
    }

    @Test void flagsSpikeWithLeadingFeatureAndThresholdFloor() {
        int n = 100;
        double[][] window = new double[2][n];
        for (int i = 0; i < n; i++) {
            window[0][i] = 100 + (i % 7) * 0.3;   // power
            window[1][i] = 230 + (i % 3) * 0.2;   // voltage
        }
        MadScorer.Score normal = MadScorer.score(window, new double[]{100.6, 230.2});
        assertFalse(normal.anomalous());
        assertTrue(normal.threshold() >= MadScorer.MIN_THRESHOLD);

        MadScorer.Score spike = MadScorer.score(window, new double[]{400, 230.2});
        assertTrue(spike.anomalous());
        assertEquals(0, spike.leadingFeature());

        MadScorer.Score sag = MadScorer.score(window, new double[]{100.6, 190});
        assertTrue(sag.anomalous());
        assertEquals(1, sag.leadingFeature());
    }
}
