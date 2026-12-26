@echo off
rem Double-click to start. Installs Echodive the first time.
cd /d "%~dp0"
if not exist ".venv\Scripts\echodive.exe" (
  powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 || (pause & exit /b 1)
)
".venv\Scripts\echodive.exe" app
if errorlevel 1 pause
