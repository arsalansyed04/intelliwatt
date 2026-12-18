# Initial viva Q&A
1. Why REST polling? BUILD_SPEC requires 2-second REST polling and forbids browser WebSocket/SSE.
2. Why provenance labels? DEVICE, SIMULATOR, IMPORT and DEMO data have different evidential value.
3. Is health score a safety certification? No, analytical only.
4. Does simulator data prove hardware works? No, it tests software paths only.
5. Are rewards implemented? Server-side verification is not implemented; no points are awarded.
6. Does ML health prove forecasting works? No, the forecast scoring routes are not integrated. Anomaly detection is integrated: the backend scores every reading against a rolling window in memory.
7. Has firmware been tested? No firmware changes or physical tests were performed.
8. Is MySQL verified? No; default profile is H2 and MySQL is the target.
9. Does a queued relay command prove execution? No; physical acknowledgement is required.
10. Can dashboard work without ML? Yes, the ML-offline status is displayed while stored readings remain visible.
