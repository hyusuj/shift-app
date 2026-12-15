@echo off
setlocal
pushd "%~dp0"
if not exist ".env" (
  echo .env is missing in this project folder.
  popd
  pause
  exit /b 1
)

echo Switching the SHIFT Docker project to this Z: folder.
echo Existing containers will stop; the MySQL volume and its data will be kept.
docker compose down
if errorlevel 1 goto failed
docker compose up -d --build
if errorlevel 1 goto failed
docker compose ps
start "" "http://localhost:5000/"
popd
exit /b 0

:failed
echo Could not start SHIFT from this folder. Review the Docker output above.
docker compose ps
popd
pause
exit /b 1