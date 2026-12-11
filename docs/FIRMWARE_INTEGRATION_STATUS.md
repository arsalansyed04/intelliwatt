# Firmware integration status

The original user-provided sketch remains preserved under `firmware/backup/`. The project sketch at `firmware/esp32_pzem_monitor/esp32_pzem_monitor.ino` adds authenticated telemetry posting and a bounded ring buffer/network task while preserving the original local dashboard and protection code paths.

Status: **NOT VERIFIED ON HARDWARE**. The sketch must compile against the user's installed ESP32 board package/libraries and must pass the bench checklist in `firmware/esp32_pzem_monitor/README_FLASHING.md` before upload to the physical rig. No safety guarantee is implied.

The current backend scaffold accepts device readings but does not yet expose a device-authenticated command-poll/acknowledgement protocol, so remote relay control is not integrated. Local ESP32 dashboard relay controls remain separate. Device provisioning also needs a DEVICE database row and linked appliance; the simulator seed is not a physical-device identity.
