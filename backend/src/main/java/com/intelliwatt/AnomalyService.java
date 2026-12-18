package com.intelliwatt;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.stereotype.Service;

import java.sql.PreparedStatement;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Live anomaly detection on incoming readings, with no database lookups on the hot path.
 * <p>
 * Each appliance has a rolling window of its most recent readings, held in memory. A new reading is scored against
 * that window with {@link MadScorer} <em>before</em> it joins the window, then it is added and the oldest one drops
 * out. After a backend restart the window is refilled once from the database, so detection resumes without a fresh
 * warm-up.
 * <p>
 * Consecutive anomalous readings form one episode: the first inserts a row into {@code anomaly_events}, the rest only
 * extend it (end time, sample count, peak score). This stops one sustained fault from writing hundreds of rows.
 */
@Service
public class AnomalyService {
    /** Features scored for every reading, in this order. */
    public static final List<String> FEATURES = List.of("power", "current", "voltage");

    private final JdbcTemplate db;
    private final int windowSize;
    private final int minSamples;
    private final Map<Long, Window> windows = new ConcurrentHashMap<>();

    public AnomalyService(JdbcTemplate db,
                          @Value("${intelliwatt.anomaly.window-size:120}") int windowSize,
                          @Value("${intelliwatt.anomaly.min-samples:30}") int minSamples) {
        this.db = db;
        this.windowSize = Math.max(10, windowSize);
        this.minSamples = Math.max(5, Math.min(minSamples, this.windowSize));
    }

    /** Outcome of scoring one reading. {@code z} and {@code threshold} are NaN while the window is warming up. */
    public record Result(boolean warmingUp, boolean anomalous, double z, double threshold, String leadingFeature,
                         int windowSamples) {
        public Map<String, Object> toMap() {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("warmingUp", warmingUp);
            m.put("anomalous", anomalous);
            m.put("robustZ", Double.isNaN(z) ? null : round(z));
            m.put("threshold", Double.isNaN(threshold) ? null : round(threshold));
            m.put("leadingFeature", leadingFeature);
            m.put("windowSamples", windowSamples);
            return m;
        }
    }

    private static final class Window {
        final double[][] values;   // [feature][slot], a ring buffer per feature
        final boolean[] flagged;   // [slot], whether that sample was itself flagged
        int count, next;
        Long openEventId;          // episode currently being extended, if any

        Window(int features, int size) { values = new double[features][size]; flagged = new boolean[size]; }

        boolean[] flaggedSnapshot() { return count < flagged.length ? Arrays.copyOf(flagged, count) : flagged.clone(); }

        double[][] snapshot() {
            double[][] out = new double[values.length][count];
            for (int f = 0; f < values.length; f++) {
                if (count < values[f].length) System.arraycopy(values[f], 0, out[f], 0, count);
                else out[f] = values[f].clone();
            }
            return out;
        }

        void add(double[] sample, boolean wasFlagged) {
            for (int f = 0; f < values.length; f++) values[f][next] = sample[f];
            flagged[next] = wasFlagged;
            next = (next + 1) % values[0].length;
            if (count < values[0].length) count++;
        }
    }

    /**
     * Load the appliance's window from the database if this is its first reading since startup. Call it
     * <em>before</em> inserting the new reading, so the reading is not loaded as part of its own baseline.
     */
    public void warm(long applianceId) {
        windows.computeIfAbsent(applianceId, id -> {
            Window w = new Window(FEATURES.size(), windowSize);
            List<Map<String, Object>> rows = db.queryForList(
                    "SELECT power,current,voltage FROM energy_readings WHERE appliance_id=? ORDER BY ts DESC,id DESC LIMIT ?",
                    id, windowSize);
            for (int i = rows.size() - 1; i >= 0; i--) w.add(features(rows.get(i)), false);
            return w;
        });
    }

    /** Score a stored reading, add it to the window, and record or extend an anomaly episode. */
    public Result observe(long applianceId, Instant ts, double power, double current, double voltage, String source) {
        warm(applianceId);
        Window w = windows.get(applianceId);
        double[] sample = {power, current, voltage};
        synchronized (w) {
            if (w.count < minSamples) {
                w.add(sample, false);
                w.openEventId = null;
                return new Result(true, false, Double.NaN, Double.NaN, null, w.count);
            }
            MadScorer.Score s = MadScorer.score(w.snapshot(), sample, w.flaggedSnapshot());
            int samples = w.count;
            w.add(sample, s.anomalous());
            String lead = FEATURES.get(s.leadingFeature());
            if (!s.anomalous()) {
                w.openEventId = null;
                return new Result(false, false, s.z(), s.threshold(), lead, samples);
            }
            double value = sample[s.leadingFeature()];
            if (w.openEventId == null) {
                w.openEventId = insertEvent(applianceId, ts, lead, value, s, samples, source);
            } else {
                // peak_value and peak_feature are assigned before peak_z, so they compare against the old peak in
                // both MySQL (left-to-right SET) and H2 (original row values).
                db.update("UPDATE anomaly_events SET end_ts=?,sample_count=sample_count+1,"
                                + "peak_value=CASE WHEN ?>peak_z THEN ? ELSE peak_value END,"
                                + "peak_feature=CASE WHEN ?>peak_z THEN ? ELSE peak_feature END,"
                                + "peak_z=CASE WHEN ?>peak_z THEN ? ELSE peak_z END WHERE id=?",
                        Timestamp.from(ts), s.z(), value, s.z(), lead, s.z(), s.z(), w.openEventId);
            }
            return new Result(false, true, s.z(), s.threshold(), lead, samples);
        }
    }

    private long insertEvent(long applianceId, Instant ts, String lead, double value, MadScorer.Score s, int samples,
                             String source) {
        GeneratedKeyHolder key = new GeneratedKeyHolder();
        db.update(con -> {
            PreparedStatement ps = con.prepareStatement(
                    "INSERT INTO anomaly_events(appliance_id,start_ts,end_ts,sample_count,peak_feature,peak_value,"
                            + "peak_z,threshold,window_samples,source) VALUES(?,?,?,1,?,?,?,?,?,?)",
                    new String[]{"id"}); // only the id: H2 would also return created_at as a generated key
            ps.setLong(1, applianceId);
            ps.setTimestamp(2, Timestamp.from(ts));
            ps.setTimestamp(3, Timestamp.from(ts));
            ps.setString(4, lead);
            ps.setDouble(5, value);
            ps.setDouble(6, s.z());
            ps.setDouble(7, s.threshold());
            ps.setInt(8, samples);
            ps.setString(9, source);
            return ps;
        }, key);
        return Objects.requireNonNull(key.getKey()).longValue();
    }

    /**
     * Recorded episodes for one appliance, newest first. Keys are set here rather than through SQL aliases, because
     * H2 with DATABASE_TO_LOWER lower-cases aliases while MySQL keeps them.
     */
    public List<Map<String, Object>> events(long applianceId, Instant since) {
        return db.query("SELECT id,start_ts,end_ts,sample_count,peak_feature,peak_value,peak_z,threshold,window_samples,"
                        + "source FROM anomaly_events WHERE appliance_id=? AND end_ts>=? ORDER BY start_ts DESC,id DESC LIMIT 200",
                (rs, i) -> {
                    Map<String, Object> m = new LinkedHashMap<>();
                    m.put("id", rs.getLong("id"));
                    m.put("startTs", rs.getTimestamp("start_ts").toInstant().toString());
                    m.put("endTs", rs.getTimestamp("end_ts").toInstant().toString());
                    m.put("sampleCount", rs.getInt("sample_count"));
                    m.put("peakFeature", rs.getString("peak_feature"));
                    m.put("peakValue", rs.getDouble("peak_value"));
                    m.put("peakZ", round(rs.getDouble("peak_z")));
                    m.put("threshold", round(rs.getDouble("threshold")));
                    m.put("windowSamples", rs.getInt("window_samples"));
                    m.put("source", rs.getString("source"));
                    return m;
                },
                applianceId, Timestamp.from(since));
    }

    /** Current detector state for one appliance, for the dashboard. */
    public Map<String, Object> state(long applianceId) {
        warm(applianceId);
        Window w = windows.get(applianceId);
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("method", "Rolling-window MAD robust z-score (report Section 7.8)");
        m.put("features", FEATURES);
        m.put("windowSize", windowSize);
        m.put("minSamples", minSamples);
        synchronized (w) {
            m.put("windowSamples", w.count);
            m.put("warmingUp", w.count < minSamples);
            if (w.count >= minSamples) {
                double[][] snap = w.snapshot();
                Map<String, Object> baselines = new LinkedHashMap<>();
                for (int f = 0; f < FEATURES.size(); f++) {
                    MadScorer.Baseline b = MadScorer.baseline(snap[f]);
                    baselines.put(FEATURES.get(f), Map.of("median", round(b.median()), "scale", round(b.scale())));
                }
                m.put("baselines", baselines);
            }
            m.put("episodeOpen", w.openEventId != null);
        }
        return m;
    }

    private static double[] features(Map<String, Object> row) {
        return new double[]{num(row.get("power")), num(row.get("current")), num(row.get("voltage"))};
    }

    private static double num(Object o) { return ((Number) o).doubleValue(); }

    private static double round(double v) { return Math.round(v * 1000.0) / 1000.0; }
}
