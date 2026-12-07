@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -File "%~dp0install\Install-APE.ps1" %*
exit /b %errorlevel%
