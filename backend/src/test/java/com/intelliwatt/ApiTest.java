package com.intelliwatt;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;

import static org.hamcrest.Matchers.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

/** Verification-matrix checks T-02 and T-04 from the report, against an in-memory H2 database. */
@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = {
        "spring.datasource.url=jdbc:h2:mem:apitest;MODE=MySQL;DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
        "intelliwatt.ml-base-url=http://127.0.0.1:9", // nothing listens here: ML reported OFFLINE
        "intelliwatt.device-demo-key=test-key"
})
class ApiTest {
    @Autowired MockMvc mvc;

    static final String READING = """
            {"device_id":"sim-device-01","boot_id":7,"seq":%d,"ts_epoch_ms":0,"age_ms":0,
             "voltage":230.1,"current":0.4,"power":92.0,"energy_wh":10.5,"frequency":50.0,
             "power_factor":0.95,"relay_on":true,"fault_code":null,"rssi":-50,"source_hint":"TEST"}""";

    @Test void healthReportsDatabaseUpAndMlOffline() throws Exception {
        mvc.perform(get("/api/health")).andExpect(status().isOk())
                .andExpect(jsonPath("$.database").value("UP"))
                .andExpect(jsonPath("$.ml").value("OFFLINE"));
    }

    @Test void simulatorReadingsAreLabelledSimulator() throws Exception {
        mvc.perform(post("/api/simulator/tick")).andExpect(status().isOk())
                .andExpect(jsonPath("$.source").value("SIMULATOR"));
        mvc.perform(get("/api/appliances/1/live")).andExpect(status().isOk())
                .andExpect(jsonPath("$.source").value("SIMULATOR"));
    }

    @Test void deviceIngestionRequiresKeyAndDeduplicates() throws Exception {
        String body = READING.formatted(4242);
        mvc.perform(post("/api/device-readings").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isUnauthorized());
        mvc.perform(post("/api/device-readings").header("X-Device-Key", "test-key")
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk()).andExpect(jsonPath("$.duplicate").value(false));
        mvc.perform(post("/api/device-readings").header("X-Device-Key", "test-key")
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk()).andExpect(jsonPath("$.duplicate").value(true));
    }

    @Test void walletAwardsNoPointsAndAiDoesNotFabricateForecasts() throws Exception {
        mvc.perform(get("/api/wallet")).andExpect(status().isOk())
                .andExpect(jsonPath("$.balance").value(0));
        mvc.perform(get("/api/appliances/1/ai")).andExpect(status().isOk())
                .andExpect(jsonPath("$.forecastAvailable").value(false))
                .andExpect(jsonPath("$.modelService.status").value("OFFLINE"));
    }

    @Test void commandsAreQueuedOnly() throws Exception {
        mvc.perform(post("/api/devices/1/commands").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"type\":\"RELAY_OFF\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("PENDING"))
                .andExpect(jsonPath("$.message", containsString("Queued only")));
    }
}
