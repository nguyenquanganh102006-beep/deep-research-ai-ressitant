@echo off
setlocal
cd /d "%~dp0"
if not defined DR_PYTHON set "DR_PYTHON=.venv-demo\Scripts\python.exe"
if not exist "%DR_PYTHON%" (
  if not "%DR_PYTHON%"==".venv-demo\Scripts\python.exe" exit /b 2
  py -3.11 -m venv .venv-demo || exit /b 1
)
"%DR_PYTHON%" -X utf8 scripts\launch.py %*
exit /b %errorlevel%
