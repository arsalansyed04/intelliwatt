package com.intelliwatt;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/** End-to-end: readings posted by the device are scored live, and anomaly episodes are stored and served. */
@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = {
        "spring.datasource.url=jdbc:h2:mem:anomalytest;MODE=MySQL;DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
        "intelliwatt.ml-base-url=http://127.0.0.1:9",
        "intelliwatt.device-demo-key=test-key",
        "intelliwatt.anomaly.window-size=60",
        "intelliwatt.anomaly.min-samples=30"
})
class AnomalyApiTest {
    @Autowired MockMvc mvc;
    @Autowired JdbcTemplate jdbc;

    static final String READING = """
            {"device_id":"sim-device-01","boot_id":9,"seq":%d,"ts_epoch_ms":0,"age_ms":0,
             "voltage":%.2f,"current":%.4f,"power":%.2f,"energy_wh":1.0,"frequency":50.0,
             "power_factor":0.95,"relay_on":true,"fault_code":null,"rssi":-50,"source_hint":"TEST"}""";

    private int seq = 0;

    private ResultActions send(double power, double voltage) throws Exception {
        String body = READING.formatted(++seq, voltage, power / voltage, power);
        return mvc.perform(post("/api/device-readings").header("X-Device-Key", "test-key")
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk());
    }

    @Test void scoresLiveReadingsAndGroupsConsecutiveAnomaliesIntoOneEpisode() throws Exception {
        // warm-up: the first 30 readings are only collected
        for (int i = 0; i < 30; i++) {
            send(92 + (i % 5) * 0.5, 230 + (i % 3) * 0.2)
                    .andExpect(jsonPath("$.anomaly.warmingUp").value(true));
        }
        // a normal reading is scored and passes
        send(93, 230.2).andExpect(jsonPath("$.anomaly.warmingUp").value(false))
                .andExpect(jsonPath("$.anomaly.anomalous").value(false));
        // two spikes in a row form one episode
        send(2000, 230.2).andExpect(jsonPath("$.anomaly.anomalous").value(true));
        send(2100, 230.2).andExpect(jsonPath("$.anomaly.anomalous").value(true));
        // back to normal closes it; the next spike opens a second episode
        send(92.5, 230.0).andExpect(jsonPath("$.anomaly.anomalous").value(false));
        send(92, 180).andExpect(jsonPath("$.anomaly.anomalous").value(true))
                .andExpect(jsonPath("$.anomaly.leadingFeature").value("voltage"));

        mvc.perform(get("/api/appliances/1/anomalies")).andExpect(status().isOk())
                .andExpect(jsonPath("$.detector.warmingUp").value(false))
                .andExpect(jsonPath("$.events.length()").value(2))
                .andExpect(jsonPath("$.events[0].peakFeature").value("voltage"))
                .andExpect(jsonPath("$.events[1].sampleCount").value(2))
                .andExpect(jsonPath("$.events[1].peakValue").value(2100.0));

        mvc.perform(get("/api/appliances/1/ai")).andExpect(status().isOk())
                .andExpect(jsonPath("$.anomalyEvents.length()").value(2))
                .andExpect(jsonPath("$.forecastAvailable").value(false));

        // after a "restart", a fresh detector refills its window from the database instead of warming up again
        Map<String, Object> state = new AnomalyService(jdbc, 60, 30).state(1);
        assertEquals(false, state.get("warmingUp"));
        assertEquals(35, state.get("windowSamples")); // 30 warm-up + 5 scored
    }

    @Test void unknownApplianceIs404() throws Exception {
        mvc.perform(get("/api/appliances/999/anomalies")).andExpect(status().isNotFound());
    }
}
