# Assumptions
- H2 file-backed storage is the default for a quick local demo; MySQL 8 is the specified target and is not verified here.
- The supplied `.ino` text is preserved as a redacted backup reference only; it is not assumed to be the sketch currently flashed on the rig.
- Simulator readings exist only to exercise the software path and are never physical measurements.
- The backend checks ML health/model-list endpoints, but does not fabricate forecasts or anomaly/health scores when scoring is unavailable.
