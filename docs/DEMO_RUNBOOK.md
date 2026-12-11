# Software-only demo runbook
1. Start backend: `cd backend; .\mvnw.cmd spring-boot:run`.
2. Start frontend: `cd frontend; npm install; npm run dev`.
3. Open `http://localhost:5173`.
4. Wait for backend/database status.
5. Click **Add simulator reading**. State explicitly that readings are simulated.
6. Inspect Overview and Energy analytics.
7. If FastAPI is not running, show the ML-offline banner and do not claim forecasts are active.
8. Stop both processes with Ctrl+C. Hardware demo is NOT RUN; never demonstrate exposed mains wiring.
