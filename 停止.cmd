@echo off
setlocal
for %%I in ("%~dp0.") do set "PROJECT_DIR=%%~fI"
set "COMPOSE_FILE=%PROJECT_DIR%\docker-compose.yml"
set "ENV_FILE=%USERPROFILE%\.shift-app\.env"
if not exist "%ENV_FILE%" (
  echo Personal configuration is missing: %ENV_FILE%
  pause
  exit /b 1
)
docker compose --project-name shift-app --project-directory "%PROJECT_DIR%" --file "%COMPOSE_FILE%" --env-file "%ENV_FILE%" down
if errorlevel 1 goto failed
echo SHIFT containers stopped. The MySQL volume was kept.
pause
exit /b 0
:failed
echo Could not stop SHIFT from the shared project folder.
pause
exit /b 1
