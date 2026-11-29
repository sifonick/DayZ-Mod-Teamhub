@echo off
setlocal
python -u "%~dp0overnight.py" merge
set "rc=%errorlevel%"
pause
exit /b %rc%
