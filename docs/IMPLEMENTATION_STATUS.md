# Implementation status

## Implemented in source
- React/TypeScript dashboard: Overview, Appliances, Energy analytics, AI insights, Precautions, Wallet and System.
- Provenance badges, ML-offline banner, empty/loading/error states, two-second REST polling for live data.
- Spring Boot API, local persistent H2 demo profile, validated reading ingestion, duplicate-sample handling, simulator ingestion, analytics summary, command queue endpoint, reward-item listing.
- MySQL datasource profile and initial MySQL schema migration.
- API contract, PowerShell start/setup/test scripts, docs, firmware reference backup.

## Partial or missing
- JWT register/login, user ownership and authorization.
- Full MySQL verification (default local profile is H2).
- ML scoring, forecast, anomaly, health and precautions routes integrated end-to-end.
- Correct full 60-second bucket aggregation/backfill and scoring schedulers.
- Server-side reward verification window, baseline capture, ledger awards and redemption.
- Complete device key provisioning, hashed per-device key comparison, command SENT/ACKED/rejected workflow.
- Full API coverage and comprehensive automated tests.
- Firmware changes and physical rig testing.

## Required verification
Run backend `mvn test`; run frontend `npm install`, `npm test`, `npm run lint`, `npm run build`; start both services; open `http://localhost:5173`; click **Add simulator reading** and verify source `SIMULATOR`. Hardware tests remain NOT RUN.
