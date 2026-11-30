@echo off
rem Show how many objects already have a studio picture and how many are left,
rem across every category (what Batch_Continuous.bat works through).
cd /d "%~dp0..\..\.."
python tools\object-search\studio\check_progress.py --only all
pause
