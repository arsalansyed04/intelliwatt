# IntelliWatt Engineering Log

## 2026-10-19

### interruption - HTTP 429 Rate Limit
- **Time**: Approximately 2026-10-19T23:40:00 (estimated)
- **Cause**: Upstream NIM service returned HTTP 429 (Too Many Requests) rate limit error
- **Impact**: Training process interrupted during model training phase
- **Status**: Work preserved, ready to resume from last completed step

### Last Completed Steps Before Interruption
1. ✓ Data preparation completed successfully (iAWE archive processed)
2. ✓ Fridge next_hour model trained (2026-10-19T22:16:03)
3. ✓ Iron next_minute model trained (2026-10-19T22:15:41)
4. ✓ Fridge next_minute model trained (2026-10-19T23:39:25)
5. ✓ Laptop next_minute model trained (2026-10-19T23:39:35)
### Steps Completed After Interruption
6. ✓ Laptop next_hour model trained (2026-10-19T23:44:02)
7. ✓ Iron next_hour model trained (2026-10-19T23:44:45)

### Pending Steps After Interruption
- [ ] Model evaluation and validation
- [ ] REFIT anomaly evaluation
- [ ] ML service testing and verification
- [ ] SPEC compliance matrix creation
- [ ] Final documentation and handover preparation


## 2026-10-20 — Frontend/backend scaffold generated
- **Objective:** create a browser-facing dashboard and API scaffold from BUILD_SPEC.md while preserving the supplied firmware reference.
- **Changes:** added Spring Boot backend source, H2 demo schema, MySQL profile/migration, React/Vite/TypeScript dashboard, REST API contract, scripts, implementation-status docs.
- **Data provenance:** simulator button writes source=SIMULATOR; the UI visibly labels source.
- **Transport decision:** browser uses REST polling; no WebSocket/SSE added, matching BUILD_SPEC.
- **Firmware:** historical source copied to backup reference only and Wi-Fi credential literals redacted; no active firmware file generated, flashed or compiled.
- **Verification:** Java 21 and Node 22 are available in authoring environment. Maven executable is unavailable. `npm install` timed out; frontend dependency install/build and backend tests remain NOT RUN. No browser or physical hardware tests were run.
- **Known gaps:** auth/JWT, full ML scoring, minute bucket scoring, reward verification, device provisioning/acknowledgements and full spec API coverage remain incomplete; see docs/IMPLEMENTATION_STATUS.md.
- **Additional validation:** `tsc --noEmit` now parses the TSX source past syntax parsing but exits nonzero because npm dependencies/types are unavailable (`react`, `vitest`, `recharts`, etc.). `npm install` timed out. Full typecheck/build is NOT VERIFIED.
- **Packaging:** ZIP integrity was checked with `unzip -t`; no node_modules, target, dist, or cached build artifacts are included. This checks archive integrity only, not application runtime.
