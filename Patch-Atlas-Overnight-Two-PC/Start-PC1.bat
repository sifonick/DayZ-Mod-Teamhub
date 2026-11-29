@echo off
setlocal
python -u "%~dp0overnight.py" 1
set "rc=%errorlevel%"
pause
exit /b %rc%
