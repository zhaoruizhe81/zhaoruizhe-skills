@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONPATH=%~dp0"
set "SPSSQ_PY=python"
if exist "%~dp0.venv\Scripts\python.exe" set "SPSSQ_PY=%~dp0.venv\Scripts\python.exe"
if exist "%~dp0runtime\tools\python.exe" set "SPSSQ_PY=%~dp0runtime\tools\python.exe"
"%SPSSQ_PY%" -m spssq %*
exit /b %errorlevel%
