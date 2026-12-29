@echo off
cd /d "%~dp0"
set PORT=%1
if "%PORT%"=="" set PORT=COM9
.venv\Scripts\python.exe scope.py %PORT%
if errorlevel 1 pause
