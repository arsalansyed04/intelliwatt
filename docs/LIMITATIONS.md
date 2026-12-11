# Limitations
- This is a partial vertical-slice scaffold, not the complete BUILD_SPEC definition of done.
- Authentication/JWT and user isolation are not implemented. Keep this development server local.
- The demo device uses a known local key for simulator convenience; replace with random per-device keys and hash storage before hardware use.
- Reward verification and redemption are not implemented; no points are awarded.
- ML health is checked, but scoring/precaution/health inference is not wired end-to-end.
- Simulator values are synthetic and labelled SIMULATOR.
- Firmware is unchanged, uncompiled and unflashed.
- Analytics estimates energy by cumulative Wh differences within the query window; counter resets/wraps and boundary behavior need more tests.
- Backend, frontend and ML unit/API tests pass (`scripts/test-all.ps1`, CI). No clean-machine Windows install, browser end-to-end test or physical hardware test has been recorded from this repository yet.
