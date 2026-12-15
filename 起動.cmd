@echo off
setlocal
for %%I in ("%~dp0.") do set "PROJECT_DIR=%%~fI"
set "COMPOSE_FILE=%PROJECT_DIR%\docker-compose.yml"
set "ENV_FILE=%USERPROFILE%\.shift-app\.env"
if not exist "%ENV_FILE%" (
  echo Personal configuration is missing: %ENV_FILE%
  echo Create it by copying .env.example to %USERPROFILE%\.shift-app\.env.
  pause
  exit /b 1
)
if not exist "%COMPOSE_FILE%" (
  echo Could not find docker-compose.yml in "%PROJECT_DIR%"
  pause
  exit /b 1
)

echo Starting SHIFT from this shared project folder:
echo %PROJECT_DIR%
echo Docker Compose will update the project and keep the MySQL data volume.
docker compose --project-name shift-app --project-directory "%PROJECT_DIR%" --file "%COMPOSE_FILE%" --env-file "%ENV_FILE%" up -d --build
if errorlevel 1 goto failed
docker compose --project-name shift-app --project-directory "%PROJECT_DIR%" --file "%COMPOSE_FILE%" --env-file "%ENV_FILE%" ps
start "" "http://localhost:5000/"
exit /b 0

:failed
echo Could not start SHIFT from the shared folder. The existing containers were not deliberately stopped first.
echo Check Docker Desktop file sharing for this network location.
docker compose --project-name shift-app --project-directory "%PROJECT_DIR%" --file "%COMPOSE_FILE%" --env-file "%ENV_FILE%" ps
pause
exit /b 1
