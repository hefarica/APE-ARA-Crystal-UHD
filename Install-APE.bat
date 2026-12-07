@echo off
setlocal
cd /d "%~dp0"
where wsl.exe >nul 2>nul
if errorlevel 1 (
 echo WSL with systemd is required. On Linux run sudo bash install/install-linux.sh.
 exit /b 1
)
wsl.exe --cd "%CD%" -- sudo bash install/install-linux.sh
exit /b %errorlevel%
