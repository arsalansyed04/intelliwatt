# Verification record
Status at generation time: NOT RUN. Java source, npm install/build, API runtime, browser integration and hardware tests have not been executed in this authoring environment. The environment has Java 21 and Node 22 but no Maven executable.

## Run on Windows
1. `cd backend; .\mvnw.cmd test`
2. `cd backend; .\mvnw.cmd spring-boot:run`
3. `Invoke-RestMethod http://localhost:8080/api/health`
4. `cd frontend; npm install; npm test; npm run lint; npm run build; npm run dev`
5. Open `http://localhost:5173`, click Add simulator reading, and verify `source=SIMULATOR` in API/UI.
6. Start FastAPI separately if available; confirm status changes from OFFLINE to UP.
7. Hardware rig: NOT RUN. Do not flash firmware as part of software validation.
