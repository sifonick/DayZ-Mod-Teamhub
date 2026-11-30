@echo off
rem A trial of decal mode: photographs 6 decals turned to face the camera into
rem assets\model-images-studio\_decal_test. Nothing is uploaded and the website does not change.
rem Look at the pictures in that folder (or send Claude a screenshot) before running Batch_Decals.bat.
cd /d "%~dp0..\..\.."
python tools\object-search\studio\run_batch.py 6 --decals --test
explorer "assets\model-images-studio\_decal_test"
pause
