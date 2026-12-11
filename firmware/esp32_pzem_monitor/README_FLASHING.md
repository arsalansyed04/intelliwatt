# IntelliWatt ESP32 firmware integration (bench-test required)

## What this sketch does

- Preserves the supplied local HTTP dashboard, WebSocket display, PZEM pins, OLED, LED pins, relay pin, protection thresholds and latched-fault behavior.
- Adds backend telemetry posting to `POST /api/device-readings` using `X-Device-Key`.
- Uses a 600-sample ring buffer and a separate FreeRTOS network task, so a slow HTTP request does not block the main measurement/protection loop.
- Includes UTC epoch milliseconds when NTP is synchronized, plus `uptime_ms`-derived `age_ms`, boot ID, per-boot sequence, RSSI, relay and fault state.
- On HTTP failure, retains the oldest sample for retry; if the queue fills, the oldest sample is dropped and a counter is incremented.

## Important current integration limits

1. This firmware has not been compiled with Arduino CLI/IDE in this environment and has not been flashed or tested on the physical rig. Treat it as an integration candidate, not a verified safety controller.
2. The current IntelliWatt backend scaffold accepts readings but does not yet implement the full command-polling/acknowledgement protocol. The sketch therefore does not execute remote relay commands. Local relay control remains on the ESP32 page.
3. The backend must have a `DEVICE` device row whose `external_id` matches `DEVICE_ID`, whose `key_hash` is SHA-256 of `DEVICE_KEY`, and at least one appliance linked to that device. The demo simulator row/key is not a substitute for a physical device.
4. The supplied backend scaffold's device provisioning endpoint is incomplete; provision the row using a controlled admin/database procedure before using this firmware. Do not expose the demo backend to an untrusted network.
5. Local state-changing endpoints currently inherit the original sketch's behavior. Before using on a shared/untrusted LAN, add and verify `X-Local-Token` enforcement for `/relay`, `/reset`, and `/protection`.

## Arduino IDE setup

1. Make a backup of the sketch currently flashed on the rig. Never overwrite that backup.
2. Install ESP32 board support for Arduino and select the exact ESP32 board model used by your hardware.
3. Install these libraries through Library Manager: **Adafruit GFX Library**, **Adafruit SSD1306**, **PZEM004Tv30** by mandulaj, **WebSockets** by Markus Sattler, and **ArduinoJson is not required by this current telemetry-only build**.
4. Copy `config.example.h` to `config.h` in this sketch folder. Edit Wi-Fi SSID/password, laptop LAN IP, device external ID and device key. Keep `config.h` private.
5. Set `BACKEND_BASE_URL` to the laptop's LAN IPv4 address, e.g. `http://192.168.1.10:8080`, not `localhost`. The laptop and ESP32 must be on the same reachable LAN. Permit inbound TCP 8080 in Windows Firewall only on the Private network if needed.
6. Select the correct COM port. Compile first; do not upload if compilation fails.
7. Bench-test with the load disconnected and a second person present. Confirm boot relay OFF, PZEM read behavior, OLED, LEDs, relay OFF/ON, fault latch and reset. Then verify the backend receives `source=DEVICE` readings.

## Required safety verification before mains use

- Keep mains conductors enclosed; use an inline fuse; no exposed live conductors; have a second person present. The CT must clamp the live conductor only.
- Confirm relay OFF at boot and that a latched fault prevents relay ON.
- Verify each protection threshold with a safe test procedure appropriate to the hardware; do not deliberately create dangerous mains faults.
- Measure protection response with a timer. It is evaluated on the 1-second PZEM polling cycle plus sensor read time; do not claim a shorter response.
- Wi-Fi loss must not stop the local measurement/protection loop. Test this with the load disconnected.
- Starting a debugger/serial monitor or changing USB power settings can affect Wi-Fi stability on some ESP32 boards; close other serial tools and retest if connectivity is erratic.

## Expected backend payload

The sketch sends `device_id`, `boot_id`, `seq`, `ts_epoch_ms`, `age_ms`, `voltage`, `current`, `power`, `energy_wh`, `frequency`, `power_factor`, `relay_on`, `fault_code`, `rssi`, and `source_hint`. `source_hint` is informational; the backend chooses provenance from the authenticated device row.
