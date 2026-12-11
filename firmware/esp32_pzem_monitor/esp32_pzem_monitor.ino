#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <WebSocketsServer.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <PZEM004Tv30.h>
#include <HTTPClient.h>
#include <time.h>
#include "config.h"

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1
#define OLED_ADDRESS 0x3C

#define PZEM_RX 16
#define PZEM_TX 17

#define GREEN_LED 32
#define BLUE_LED 33
#define RED_LED 25

#define RELAY_PIN 26

#define RELAY_ON_LEVEL HIGH
#define RELAY_OFF_LEVEL LOW

// Credentials and per-device settings live in the untracked config.h.
static const char* ssid = WIFI_SSID;
static const char* password = WIFI_PASSWORD;

WebServer server(80);
WebSocketsServer webSocket(81);

HardwareSerial pzemSerial(2);

PZEM004Tv30 pzem(
  pzemSerial,
  PZEM_RX,
  PZEM_TX
);

Adafruit_SSD1306 display(
  SCREEN_WIDTH,
  SCREEN_HEIGHT,
  &Wire,
  OLED_RESET
);

float voltage = 0.0;
float current = 0.0;
float power = 0.0;
float energy = 0.0;
float frequency = 0.0;
float pf = 0.0;

bool pzemOK = false;
bool relayState = false;
bool faultActive = false;

String faultReason = "NONE";

float MAX_CURRENT = MAX_CURRENT_DEFAULT;
float MAX_POWER = MAX_POWER_DEFAULT;
float MIN_VOLTAGE = MIN_VOLTAGE_DEFAULT;
float MAX_VOLTAGE = MAX_VOLTAGE_DEFAULT;

unsigned long lastPZEMRead = 0;
unsigned long lastWebSocketSend = 0;
unsigned long lastHeartbeat = 0;

bool greenState = false;

const unsigned long PZEM_INTERVAL = 1000;
const unsigned long WEBSOCKET_INTERVAL = 1000;
const unsigned long HEARTBEAT_INTERVAL = 1000;

// Telemetry queue: the measurement/protection loop never waits for HTTP.
// Samples are kept oldest-first and the oldest is dropped only if the queue fills.
#ifndef RING_CAPACITY
#define RING_CAPACITY 150
#endif
struct TelemetrySample {
  uint32_t boot_id;
  uint32_t seq;
  uint32_t uptime_ms;
  uint64_t ts_epoch_ms;
  float voltage, current, power, energy_wh, frequency, power_factor;
  bool relay_on;
  char fault_code[24];
  int rssi;
};
static TelemetrySample telemetryRing[RING_CAPACITY];
static size_t ringHead = 0, ringTail = 0, ringCount = 0;
static portMUX_TYPE ringMux = portMUX_INITIALIZER_UNLOCKED;
static uint32_t bootId = 0;
static uint32_t sampleSequence = 0;
static volatile bool backendOnline = false;
static volatile uint32_t droppedSamples = 0;

static uint64_t epochMillisOrZero() {
  time_t now = time(nullptr);
  if (now < 1700000000) return 0; // NTP not yet synchronized
  return (uint64_t)now * 1000ULL;
}

static void enqueueTelemetry() {
  TelemetrySample sample{};
  sample.boot_id = bootId;
  sample.seq = ++sampleSequence;
  sample.uptime_ms = millis();
  sample.ts_epoch_ms = epochMillisOrZero();
  sample.voltage = voltage; sample.current = current; sample.power = power;
  sample.energy_wh = energy; sample.frequency = frequency; sample.power_factor = pf;
  sample.relay_on = relayState;
  snprintf(sample.fault_code, sizeof(sample.fault_code), "%s", faultActive ? faultReason.c_str() : "");
  sample.rssi = WiFi.isConnected() ? WiFi.RSSI() : 0;
  portENTER_CRITICAL(&ringMux);
  if (ringCount == RING_CAPACITY) {
    ringTail = (ringTail + 1) % RING_CAPACITY;
    --ringCount;
    ++droppedSamples;
  }
  telemetryRing[ringHead] = sample;
  ringHead = (ringHead + 1) % RING_CAPACITY;
  ++ringCount;
  portEXIT_CRITICAL(&ringMux);
}

static bool peekTelemetry(TelemetrySample &sample) {
  bool found = false;
  portENTER_CRITICAL(&ringMux);
  if (ringCount > 0) { sample = telemetryRing[ringTail]; found = true; }
  portEXIT_CRITICAL(&ringMux);
  return found;
}

static void popTelemetry(uint32_t boot, uint32_t seq) {
  portENTER_CRITICAL(&ringMux);
  if (ringCount > 0 && telemetryRing[ringTail].boot_id == boot && telemetryRing[ringTail].seq == seq) {
    ringTail = (ringTail + 1) % RING_CAPACITY;
    --ringCount;
  }
  portEXIT_CRITICAL(&ringMux);
}

static String sampleJson(const TelemetrySample &s) {
  String j; j.reserve(420);
  j += "{\"device_id\":\""; j += DEVICE_ID; j += "\",\"boot_id\":"; j += String(s.boot_id);
  j += ",\"seq\":"; j += String(s.seq);
  char tsBuf[24];
  snprintf(tsBuf, sizeof(tsBuf), "%llu", (unsigned long long)s.ts_epoch_ms);
  j += ",\"ts_epoch_ms\":"; j += tsBuf;
  j += ",\"age_ms\":"; j += String((uint32_t)(millis() - s.uptime_ms));
  j += ",\"voltage\":"; j += String(s.voltage, 2);
  j += ",\"current\":"; j += String(s.current, 4);
  j += ",\"power\":"; j += String(s.power, 2);
  j += ",\"energy_wh\":"; j += String(s.energy_wh, 4);
  j += ",\"frequency\":"; j += String(s.frequency, 2);
  j += ",\"power_factor\":"; j += String(s.power_factor, 3);
  j += ",\"relay_on\":"; j += (s.relay_on ? "true" : "false");
  j += ",\"fault_code\":";
  if (s.fault_code[0] != '\0') { j += "\""; j += s.fault_code; j += "\""; } else j += "null";
  j += ",\"rssi\":"; j += String(s.rssi);
  j += ",\"source_hint\":\"DEVICE\"}";
  return j;
}

static void networkTask(void *parameter) {
  (void)parameter;
  for (;;) {
    if (WiFi.status() != WL_CONNECTED) {
      backendOnline = false;
      vTaskDelay(pdMS_TO_TICKS(1000));
      continue;
    }
    TelemetrySample sample;
    if (!peekTelemetry(sample)) { vTaskDelay(pdMS_TO_TICKS(100)); continue; }
    HTTPClient http;
    String url = String(BACKEND_BASE_URL) + "/api/device-readings";
    http.setConnectTimeout(2500);
    http.setTimeout(2500);
    bool began = http.begin(url);
    if (began) {
      http.addHeader("Content-Type", "application/json");
      http.addHeader("X-Device-Key", DEVICE_KEY);
      String body = sampleJson(sample);
      int code = http.POST((uint8_t*)body.c_str(), body.length());
      backendOnline = (code >= 200 && code < 300);
      if (backendOnline) popTelemetry(sample.boot_id, sample.seq);
      else Serial.printf("Backend ingest failed: HTTP %d; sample retained\n", code);
      http.end();
    } else {
      backendOnline = false;
      Serial.println("Backend HTTP begin failed; sample retained");
    }
    // Keep network activity bounded; protection continues in loop().
    vTaskDelay(pdMS_TO_TICKS(100));
  }
}



/* =========================================================
   RELAY
   ========================================================= */

void relayON() {

  if (faultActive) {

    relayOFF();

    return;
  }

  digitalWrite(
    RELAY_PIN,
    RELAY_ON_LEVEL
  );

  relayState = true;

  Serial.println("Relay ON");
}


void relayOFF() {

  digitalWrite(
    RELAY_PIN,
    RELAY_OFF_LEVEL
  );

  relayState = false;

  Serial.println("Relay OFF");
}


/* =========================================================
   FAULT
   ========================================================= */

void setFault(String reason) {

  faultActive = true;

  faultReason = reason;

  relayOFF();

  digitalWrite(
    RED_LED,
    HIGH
  );

  digitalWrite(
    BLUE_LED,
    LOW
  );

  Serial.println();
  Serial.println("========== FAULT ==========");
  Serial.print("Reason: ");
  Serial.println(faultReason);
  Serial.println("============================");
}


void resetFault() {

  faultActive = false;

  faultReason = "NONE";

  relayOFF();

  digitalWrite(
    RED_LED,
    LOW
  );

  Serial.println("Fault reset");
  Serial.println("Relay remains OFF");
}


/* =========================================================
   LEDs
   ========================================================= */

void updateLEDs() {

  if (faultActive) {

    digitalWrite(
      RED_LED,
      HIGH
    );

    digitalWrite(
      BLUE_LED,
      LOW
    );

  } else {

    digitalWrite(
      RED_LED,
      LOW
    );

    if (relayState) {

      digitalWrite(
        BLUE_LED,
        HIGH
      );

    } else {

      digitalWrite(
        BLUE_LED,
        LOW
      );
    }
  }
}


void updateGreenLED() {

  if (
    millis() - lastHeartbeat >=
    HEARTBEAT_INTERVAL
  ) {

    lastHeartbeat = millis();

    greenState = !greenState;

    digitalWrite(
      GREEN_LED,
      greenState
    );
  }
}


/* =========================================================
   PZEM
   ========================================================= */

void readPZEM() {

  float v = pzem.voltage();
  float c = pzem.current();
  float p = pzem.power();
  float e = pzem.energy();
  float f = pzem.frequency();
  float powerFactor = pzem.pf();

  if (
    isnan(v) ||
    isnan(c) ||
    isnan(p) ||
    isnan(e) ||
    isnan(f) ||
    isnan(powerFactor)
  ) {

    pzemOK = false;

    Serial.println("PZEM read error");

    return;
  }

  pzemOK = true;

  voltage = v;
  current = c;
  power = p;
  energy = e;
  frequency = f;
  pf = powerFactor;

  Serial.println();
  Serial.println("========== PZEM ==========");

  Serial.print("Voltage   : ");
  Serial.print(voltage, 1);
  Serial.println(" V");

  Serial.print("Current   : ");
  Serial.print(current, 3);
  Serial.println(" A");

  Serial.print("Power     : ");
  Serial.print(power, 1);
  Serial.println(" W");

  Serial.print("Energy    : ");
  Serial.print(energy, 3);
  Serial.println(" Wh");

  Serial.print("Frequency : ");
  Serial.print(frequency, 1);
  Serial.println(" Hz");

  Serial.print("PF        : ");
  Serial.println(pf, 2);

  Serial.println("==========================");
}


/* =========================================================
   PROTECTION
   ========================================================= */

void checkProtection() {

  if (!pzemOK) {
    return;
  }

  if (current > MAX_CURRENT) {

    if (!faultActive) {
      setFault("OVERCURRENT");
    }

    return;
  }

  if (power > MAX_POWER) {

    if (!faultActive) {
      setFault("OVERPOWER");
    }

    return;
  }

  if (voltage < MIN_VOLTAGE) {

    if (!faultActive) {
      setFault("UNDERVOLTAGE");
    }

    return;
  }

  if (voltage > MAX_VOLTAGE) {

    if (!faultActive) {
      setFault("OVERVOLTAGE");
    }

    return;
  }
}


/* =========================================================
   OLED
   ========================================================= */

void updateOLED() {

  display.clearDisplay();

  display.setTextColor(
    SSD1306_WHITE
  );

  display.setTextSize(1);

  display.setCursor(
    0,
    0
  );

  display.print(
    "IntelliWatt"
  );

  display.setCursor(
    82,
    0
  );

  if (faultActive) {

    display.print(
      "FAULT"
    );

  } else {

    display.print(
      "OK"
    );
  }

  display.drawLine(
    0,
    10,
    127,
    10,
    SSD1306_WHITE
  );

  display.setCursor(
    0,
    15
  );

  display.print(
    "V:"
  );

  display.print(
    voltage,
    1
  );

  display.print(
    "V"
  );

  display.setCursor(
    64,
    15
  );

  display.print(
    "I:"
  );

  display.print(
    current,
    3
  );

  display.print(
    "A"
  );

  display.setCursor(
    0,
    27
  );

  display.print(
    "P:"
  );

  display.print(
    power,
    1
  );

  display.print(
    "W"
  );

  display.setCursor(
    64,
    27
  );

  display.print(
    "PF:"
  );

  display.print(
    pf,
    2
  );

  display.setCursor(
    0,
    39
  );

  display.print(
    "F:"
  );

  display.print(
    frequency,
    1
  );

  display.print(
    "Hz"
  );

  display.setCursor(
    64,
    39
  );

  display.print(
    "E:"
  );

  display.print(
    energy,
    0
  );

  display.print(
    "Wh"
  );

  display.setCursor(
    0,
    53
  );

  if (faultActive) {

    display.print(
      "FAULT:"
    );

    display.print(
      faultReason
    );

  } else {

    display.print(
      "Relay:"
    );

    if (relayState) {

      display.print(
        "ON"
      );

    } else {

      display.print(
        "OFF"
      );
    }
  }

  display.display();
}


/* =========================================================
   JSON
   ========================================================= */

String jsonData() {

  String json = "{";

  json += "\"voltage\":";
  json += String(
    voltage,
    1
  );

  json += ",\"current\":";
  json += String(
    current,
    3
  );

  json += ",\"power\":";
  json += String(
    power,
    1
  );

  json += ",\"energy\":";
  json += String(
    energy,
    3
  );

  json += ",\"frequency\":";
  json += String(
    frequency,
    1
  );

  json += ",\"pf\":";
  json += String(
    pf,
    2
  );

  json += ",\"relay\":";
  json += relayState
    ? "true"
    : "false";

  json += ",\"fault\":";
  json += faultActive
    ? "true"
    : "false";

  json += ",\"faultReason\":\"";
  json += faultReason;
  json += "\"";

  json += ",\"pzem\":";
  json += pzemOK
    ? "true"
    : "false";

  json += ",\"maxCurrent\":";
  json += String(
    MAX_CURRENT,
    2
  );

  json += ",\"maxPower\":";
  json += String(
    MAX_POWER,
    1
  );

  json += ",\"minVoltage\":";
  json += String(
    MIN_VOLTAGE,
    1
  );

  json += ",\"maxVoltage\":";
  json += String(
    MAX_VOLTAGE,
    1
  );

  json += "}";

  return json;
}


/* =========================================================
   WEBSOCKET
   ========================================================= */

void sendWebSocketData() {

  if (
    millis() - lastWebSocketSend >=
    WEBSOCKET_INTERVAL
  ) {

    lastWebSocketSend = millis();

    String data = jsonData();

    webSocket.broadcastTXT(
      data
    );
  }
}


void webSocketEvent(
  uint8_t clientNum,
  WStype_t type,
  uint8_t* payload,
  size_t length
) {

  if (
    type == WStype_CONNECTED
  ) {

    Serial.print(
      "WebSocket client connected: "
    );

    Serial.println(
      clientNum
    );

    String data = jsonData();

    webSocket.sendTXT(
      clientNum,
      data
    );

  }

  else if (
    type == WStype_DISCONNECTED
  ) {

    Serial.print(
      "WebSocket client disconnected: "
    );

    Serial.println(
      clientNum
    );

  }

  else if (
    type == WStype_TEXT
  ) {

    Serial.println(
      "WebSocket message ignored"
    );
  }
}


/* =========================================================
   WEB PAGE
   ========================================================= */

void handleRoot() {

  String html;

  html.reserve(12000);

  html += "<!DOCTYPE html>";
  html += "<html>";
  html += "<head>";

  html += "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">";

  html += "<title>IntelliWatt</title>";

  html += "<style>";

  html += "body{";
  html += "font-family:Arial,sans-serif;";
  html += "background:#111;";
  html += "color:white;";
  html += "margin:0;";
  html += "padding:20px;";
  html += "}";

  html += "h1{text-align:center;}";

  html += ".status{";
  html += "text-align:center;";
  html += "padding:15px;";
  html += "margin-bottom:20px;";
  html += "border-radius:10px;";
  html += "background:#222;";
  html += "line-height:1.8;";
  html += "}";

  html += ".grid{";
  html += "display:grid;";
  html += "grid-template-columns:repeat(auto-fit,minmax(160px,1fr));";
  html += "gap:15px;";
  html += "}";

  html += ".card{";
  html += "background:#1e1e1e;";
  html += "padding:20px;";
  html += "border-radius:12px;";
  html += "text-align:center;";
  html += "}";

  html += ".value{";
  html += "font-size:28px;";
  html += "font-weight:bold;";
  html += "margin-top:10px;";
  html += "}";

  html += "button{";
  html += "padding:12px 20px;";
  html += "margin:5px;";
  html += "border:none;";
  html += "border-radius:8px;";
  html += "cursor:pointer;";
  html += "font-size:16px;";
  html += "}";

  html += ".on{background:#2ecc71;}";
  html += ".off{background:#e74c3c;color:white;}";
  html += ".reset{background:#3498db;color:white;}";
  html += ".save{background:#f39c12;color:white;}";

  html += "input{";
  html += "width:90%;";
  html += "padding:10px;";
  html += "margin:7px 0 15px 0;";
  html += "border-radius:6px;";
  html += "border:none;";
  html += "box-sizing:border-box;";
  html += "}";

  html += ".section{";
  html += "background:#1e1e1e;";
  html += "padding:20px;";
  html += "border-radius:12px;";
  html += "margin-top:20px;";
  html += "}";

  html += ".label{color:#aaa;}";

  html += "</style>";

  html += "</head>";

  html += "<body>";

  html += "<h1>IntelliWatt</h1>";

  html += "<div class=\"status\">";

  html += "WebSocket: ";
  html += "<span id=\"connection\">Connecting...</span>";

  html += "<br>";

  html += "PZEM: ";
  html += "<span id=\"pzem\">---</span>";

  html += "<br>";

  html += "Relay: ";
  html += "<span id=\"relay\">---</span>";

  html += "<br>";

  html += "Fault: ";
  html += "<span id=\"fault\">---</span>";

  html += "</div>";

  html += "<div class=\"grid\">";

  html += "<div class=\"card\">";
  html += "<div class=\"label\">Voltage</div>";
  html += "<div class=\"value\" id=\"voltage\">---</div>";
  html += "</div>";

  html += "<div class=\"card\">";
  html += "<div class=\"label\">Current</div>";
  html += "<div class=\"value\" id=\"current\">---</div>";
  html += "</div>";

  html += "<div class=\"card\">";
  html += "<div class=\"label\">Power</div>";
  html += "<div class=\"value\" id=\"power\">---</div>";
  html += "</div>";

  html += "<div class=\"card\">";
  html += "<div class=\"label\">Energy</div>";
  html += "<div class=\"value\" id=\"energy\">---</div>";
  html += "</div>";

  html += "<div class=\"card\">";
  html += "<div class=\"label\">Frequency</div>";
  html += "<div class=\"value\" id=\"frequency\">---</div>";
  html += "</div>";

  html += "<div class=\"card\">";
  html += "<div class=\"label\">Power Factor</div>";
  html += "<div class=\"value\" id=\"pf\">---</div>";
  html += "</div>";

  html += "</div>";

  html += "<div class=\"section\">";

  html += "<h2>Relay Control</h2>";

  html += "<button class=\"on\" onclick=\"relayControl('on')\">";
  html += "Relay ON";
  html += "</button>";

  html += "<button class=\"off\" onclick=\"relayControl('off')\">";
  html += "Relay OFF";
  html += "</button>";

  html += "<button class=\"reset\" onclick=\"resetFault()\">";
  html += "Reset Fault";
  html += "</button>";

  html += "</div>";

  html += "<div class=\"section\">";

  html += "<h2>Protection Settings</h2>";

  html += "<form onsubmit=\"saveProtection(event)\">";

  html += "<label>Maximum Current (A)</label><br>";

  html += "<input type=\"number\" id=\"maxCurrent\" step=\"0.1\" min=\"0.1\" required>";

  html += "<br>";

  html += "<label>Maximum Power (W)</label><br>";

  html += "<input type=\"number\" id=\"maxPower\" step=\"1\" min=\"1\" required>";

  html += "<br>";

  html += "<label>Minimum Voltage (V)</label><br>";

  html += "<input type=\"number\" id=\"minVoltage\" step=\"1\" min=\"1\" required>";

  html += "<br>";

  html += "<label>Maximum Voltage (V)</label><br>";

  html += "<input type=\"number\" id=\"maxVoltage\" step=\"1\" min=\"1\" required>";

  html += "<br>";

  html += "<button class=\"save\" type=\"submit\">";
  html += "Save Protection Settings";
  html += "</button>";

  html += "</form>";

  html += "<p id=\"saveStatus\"></p>";

  html += "</div>";

  html += "<script>";

  html += "let ws;";

  html += "function connectWebSocket(){";

  html += "ws=new WebSocket('ws://'+location.hostname+':81/');";

  html += "ws.onopen=function(){";

  html += "document.getElementById('connection').innerText='Connected';";

  html += "};";

  html += "ws.onclose=function(){";

  html += "document.getElementById('connection').innerText='Disconnected';";

  html += "setTimeout(connectWebSocket,2000);";

  html += "};";

  html += "ws.onerror=function(){";

  html += "document.getElementById('connection').innerText='Error';";

  html += "};";

  html += "ws.onmessage=function(event){";

  html += "const data=JSON.parse(event.data);";

  html += "document.getElementById('voltage').innerText=Number(data.voltage).toFixed(1)+' V';";

  html += "document.getElementById('current').innerText=Number(data.current).toFixed(3)+' A';";

  html += "document.getElementById('power').innerText=Number(data.power).toFixed(1)+' W';";

  html += "document.getElementById('energy').innerText=Number(data.energy).toFixed(3)+' Wh';";

  html += "document.getElementById('frequency').innerText=Number(data.frequency).toFixed(1)+' Hz';";

  html += "document.getElementById('pf').innerText=Number(data.pf).toFixed(2);";

  html += "document.getElementById('relay').innerText=data.relay?'ON':'OFF';";

  html += "document.getElementById('pzem').innerText=data.pzem?'Connected':'Error';";

  html += "document.getElementById('fault').innerText=data.fault?data.faultReason:'NORMAL';";

  html += "document.getElementById('maxCurrent').value=data.maxCurrent;";

  html += "document.getElementById('maxPower').value=data.maxPower;";

  html += "document.getElementById('minVoltage').value=data.minVoltage;";

  html += "document.getElementById('maxVoltage').value=data.maxVoltage;";

  html += "};";

  html += "}";

  html += "function relayControl(state){";

  html += "fetch('/relay?state='+encodeURIComponent(state))";

  html += ".then(function(response){return response.text();})";

  html += ".then(function(data){console.log(data);})";

  html += ".catch(function(error){console.log(error);});";

  html += "}";

  html += "function resetFault(){";

  html += "fetch('/reset')";

  html += ".then(function(response){return response.text();})";

  html += ".then(function(data){console.log(data);})";

  html += ".catch(function(error){console.log(error);});";

  html += "}";

  html += "function saveProtection(event){";

  html += "event.preventDefault();";

  html += "const maxCurrent=document.getElementById('maxCurrent').value;";

  html += "const maxPower=document.getElementById('maxPower').value;";

  html += "const minVoltage=document.getElementById('minVoltage').value;";

  html += "const maxVoltage=document.getElementById('maxVoltage').value;";

  html += "if(Number(minVoltage)>=Number(maxVoltage)){";

  html += "document.getElementById('saveStatus').innerText='Minimum voltage must be lower than maximum voltage';";

  html += "return;";

  html += "}";

  html += "const formData=new URLSearchParams();";

  html += "formData.append('current',maxCurrent);";

  html += "formData.append('power',maxPower);";

  html += "formData.append('minv',minVoltage);";

  html += "formData.append('maxv',maxVoltage);";

  html += "document.getElementById('saveStatus').innerText='Saving...';";

  html += "fetch('/protection',{";

  html += "method:'POST',";

  html += "headers:{'Content-Type':'application/x-www-form-urlencoded'},";

  html += "body:formData";

  html += "})";

  html += ".then(function(response){return response.text();})";

  html += ".then(function(data){";

  html += "document.getElementById('saveStatus').innerText=data;";

  html += "})";

  html += ".catch(function(error){";

  html += "document.getElementById('saveStatus').innerText='Error updating protection settings';";

  html += "});";

  html += "}";

  html += "connectWebSocket();";

  html += "</script>";

  html += "</body>";

  html += "</html>";

  server.send(
    200,
    "text/html",
    html
  );
}


/* =========================================================
   API - READ ONLY
   ========================================================= */

void handleAPIData() {

  String data = jsonData();

  server.send(
    200,
    "application/json",
    data
  );
}


/* =========================================================
   RELAY API
   ========================================================= */

void handleRelay() {

  if (!server.hasArg("state")) {

    server.send(
      400,
      "text/plain",
      "Missing state"
    );

    return;
  }

  String state =
    server.arg("state");

  state.toLowerCase();

  if (state == "on") {

    if (faultActive) {

      server.send(
        403,
        "text/plain",
        "Cannot turn relay ON: fault active"
      );

      return;
    }

    relayON();

    updateLEDs();
    updateOLED();

    String data = jsonData();

    webSocket.broadcastTXT(
      data
    );

    server.send(
      200,
      "text/plain",
      "Relay ON"
    );

    return;
  }

  if (state == "off") {

    relayOFF();

    updateLEDs();
    updateOLED();

    String data = jsonData();

    webSocket.broadcastTXT(
      data
    );

    server.send(
      200,
      "text/plain",
      "Relay OFF"
    );

    return;
  }

  server.send(
    400,
    "text/plain",
    "Invalid state"
  );
}


/* =========================================================
   RESET API
   ========================================================= */

void handleReset() {

  resetFault();

  updateLEDs();
  updateOLED();

  String data = jsonData();

  webSocket.broadcastTXT(
    data
  );

  server.send(
    200,
    "text/plain",
    "Fault reset. Relay remains OFF."
  );
}


/* =========================================================
   PROTECTION API
   ========================================================= */

void handleProtection() {

  if (
    !server.hasArg("current") ||
    !server.hasArg("power") ||
    !server.hasArg("minv") ||
    !server.hasArg("maxv")
  ) {

    server.send(
      400,
      "text/plain",
      "Missing protection parameters"
    );

    return;
  }

  float newMaxCurrent =
    server.arg("current").toFloat();

  float newMaxPower =
    server.arg("power").toFloat();

  float newMinVoltage =
    server.arg("minv").toFloat();

  float newMaxVoltage =
    server.arg("maxv").toFloat();

  if (
    newMaxCurrent <= 0 ||
    newMaxPower <= 0 ||
    newMinVoltage <= 0 ||
    newMaxVoltage <= 0
  ) {

    server.send(
      400,
      "text/plain",
      "Invalid protection values"
    );

    return;
  }

  if (
    newMinVoltage >=
    newMaxVoltage
  ) {

    server.send(
      400,
      "text/plain",
      "Minimum voltage must be lower than maximum voltage"
    );

    return;
  }

  MAX_CURRENT =
    newMaxCurrent;

  MAX_POWER =
    newMaxPower;

  MIN_VOLTAGE =
    newMinVoltage;

  MAX_VOLTAGE =
    newMaxVoltage;

  Serial.println();
  Serial.println("===== PROTECTION UPDATED =====");

  Serial.print("Maximum Current: ");
  Serial.print(MAX_CURRENT);
  Serial.println(" A");

  Serial.print("Maximum Power: ");
  Serial.print(MAX_POWER);
  Serial.println(" W");

  Serial.print("Minimum Voltage: ");
  Serial.print(MIN_VOLTAGE);
  Serial.println(" V");

  Serial.print("Maximum Voltage: ");
  Serial.print(MAX_VOLTAGE);
  Serial.println(" V");

  Serial.println("==============================");

  String data = jsonData();

  webSocket.broadcastTXT(
    data
  );

  server.send(
    200,
    "text/plain",
    "Protection settings updated successfully"
  );
}


/* =========================================================
   SETUP
   ========================================================= */

void setup() {

  Serial.begin(
    115200
  );

  pinMode(
    GREEN_LED,
    OUTPUT
  );

  pinMode(
    BLUE_LED,
    OUTPUT
  );

  pinMode(
    RED_LED,
    OUTPUT
  );

  pinMode(
    RELAY_PIN,
    OUTPUT
  );

  relayOFF();

  digitalWrite(
    GREEN_LED,
    LOW
  );

  digitalWrite(
    BLUE_LED,
    LOW
  );

  digitalWrite(
    RED_LED,
    LOW
  );

  Wire.begin(
    21,
    22
  );

  if (
    !display.begin(
      SSD1306_SWITCHCAPVCC,
      OLED_ADDRESS
    )
  ) {

    Serial.println(
      "OLED initialization failed"
    );

  } else {

    display.clearDisplay();

    display.setTextColor(
      SSD1306_WHITE
    );

    display.setTextSize(2);

    display.setCursor(
      10,
      10
    );

    display.println(
      "Intelli"
    );

    display.setCursor(
      10,
      35
    );

    display.println(
      "Watt"
    );

    display.display();

    delay(1500);
  }

  pzemSerial.begin(
    9600,
    SERIAL_8N1,
    PZEM_RX,
    PZEM_TX
  );

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(ssid, password);
  Serial.print("Connecting to WiFi");
  const unsigned long wifiStart = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - wifiStart < 20000) {
    delay(250);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("WiFi connected");
    configTime(0, 0, "pool.ntp.org", "time.nist.gov");
  } else {
    Serial.println("WiFi not connected yet; firmware continues safely and retries in background");
  }
  bootId = esp_random();
  if (bootId == 0) bootId = 1;
  xTaskCreatePinnedToCore(networkTask, "iwatt-network", 8192, nullptr, 1, nullptr, 0);

  Serial.print(
    "ESP32 IP: "
  );

  Serial.println(
    WiFi.localIP()
  );

  Serial.print(
    "Dashboard: http://"
  );

  Serial.println(
    WiFi.localIP()
  );

  Serial.print(
    "WebSocket: ws://"
  );

  Serial.print(
    WiFi.localIP()
  );

  Serial.println(
    ":81/"
  );


  /* HTTP ROUTES */

  server.on(
    "/",
    HTTP_GET,
    handleRoot
  );

  server.on(
    "/api/data",
    HTTP_GET,
    handleAPIData
  );

  server.on(
    "/relay",
    HTTP_GET,
    handleRelay
  );

  server.on(
    "/reset",
    HTTP_GET,
    handleReset
  );

  server.on(
    "/protection",
    HTTP_POST,
    handleProtection
  );


  /* START SERVERS */

  server.begin();

  webSocket.begin();

  webSocket.onEvent(
    webSocketEvent
  );

  Serial.println(
    "HTTP server started"
  );

  Serial.println(
    "WebSocket server started"
  );

  Serial.println();

  Serial.println(
    "Default protection:"
  );

  Serial.print(
    "Current: "
  );

  Serial.print(
    MAX_CURRENT
  );

  Serial.println(
    " A"
  );

  Serial.print(
    "Power: "
  );

  Serial.print(
    MAX_POWER
  );

  Serial.println(
    " W"
  );

  Serial.print(
    "Min Voltage: "
  );

  Serial.print(
    MIN_VOLTAGE
  );

  Serial.println(
    " V"
  );

  Serial.print(
    "Max Voltage: "
  );

  Serial.print(
    MAX_VOLTAGE
  );

  Serial.println(
    " V"
  );

  updateLEDs();
  updateOLED();
}


/* =========================================================
   LOOP
   ========================================================= */

void loop() {

  server.handleClient();

  webSocket.loop();

  updateGreenLED();

  if (
    millis() - lastPZEMRead >=
    PZEM_INTERVAL
  ) {

    lastPZEMRead = millis();

    readPZEM();

    checkProtection();
    if (pzemOK) enqueueTelemetry();

    updateLEDs();

    updateOLED();
  }

  sendWebSocketData();
}