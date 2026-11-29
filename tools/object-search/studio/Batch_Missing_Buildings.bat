@echo off
cd /d "%~dp0..\..\.."
python tools\object-search\studio\run_batch.py 100 --missing-set buildings --push
pause
