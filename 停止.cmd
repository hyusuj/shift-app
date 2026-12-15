@echo off
setlocal
pushd "%~dp0"
docker compose down
if errorlevel 1 goto failed
echo SHIFT containers stopped. MySQL data was kept.
popd
pause
exit /b 0
:failed
echo Could not stop SHIFT from this folder.
popd
pause
exit /b 1