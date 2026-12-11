@echo off
setlocal
where mvn >nul 2>nul
if %ERRORLEVEL% EQU 0 (
  mvn %*
  exit /b %ERRORLEVEL%
)
set "PROJECT_DIR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $base=Join-Path '%PROJECT_DIR%' '.tools'; $mavenHome=Join-Path $base 'apache-maven-3.9.9'; if (!(Test-Path (Join-Path $mavenHome 'bin/mvn.cmd'))) { New-Item -ItemType Directory -Force -Path $base | Out-Null; $zip=Join-Path $base 'maven.zip'; Invoke-WebRequest 'https://archive.apache.org/dist/maven/maven-3/3.9.9/binaries/apache-maven-3.9.9-bin.zip' -OutFile $zip; Expand-Archive -Force $zip $base; Remove-Item $zip; }; & (Join-Path $mavenHome 'bin/mvn.cmd') %*; exit $LASTEXITCODE"
exit /b %ERRORLEVEL%
