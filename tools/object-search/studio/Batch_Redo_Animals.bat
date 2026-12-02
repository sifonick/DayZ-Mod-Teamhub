@echo off
rem Photographs every animal again, even the ones that already have a picture.
rem They used to fall out of shot as soon as they appeared; now they stay put.
rem Leave the PC alone while it runs, and turn off Discord/Windows notifications.
cd /d "%~dp0..\..\.."
python tools\object-search\studio\run_batch.py 500 --only Animals --redo --one-pc --push
pause
