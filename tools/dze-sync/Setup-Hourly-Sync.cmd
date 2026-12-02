@echo off
rem One-time setup: choose your .dze folder, paste your community ID and DZE sync key,
rem and register an hourly Windows task that sends new or changed builds.
cd /d "%~dp0"
python dze_sync.py --setup
echo.
echo Trying it once now (dry run, nothing is sent):
python dze_sync.py --dry-run
pause
