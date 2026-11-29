@echo off
setlocal
python -u "%~dp0overnight.py" 2
set "rc=%errorlevel%"
pause
exit /b %rc%
