# Firmware status
The supplied historical `.ino` text is retained as a redacted backup reference only. It includes a local web server and WebSocket server; do not assume it is the currently flashed sketch. No firmware has been modified, compiled or flashed by this task.

Before future firmware changes, confirm the baseline currently flashed on the rig, preserve working protection/OLED/LED/pin behavior, move secrets to ignored `config.h`, and compile/bench-test each change. Hardware verification remains NOT RUN. Browser live updates must use REST polling every 2 seconds per BUILD_SPEC, regardless of any existing local firmware websocket.
