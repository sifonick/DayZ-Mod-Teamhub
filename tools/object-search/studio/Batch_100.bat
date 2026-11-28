@echo off
rem Photograph the next 100 objects, add them to the Object Finder, and upload everything
rem to GitHub so the website picks them up too - no extra step needed.
cd /d "%~dp0..\..\.."
python tools\object-search\studio\run_batch.py 100 --push
pause
