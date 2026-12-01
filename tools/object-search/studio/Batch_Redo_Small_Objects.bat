@echo off
rem Photographs gear, weapons and clothing again, even the ones that already have a picture.
rem Small objects (batteries, bandages, ammo...) used to come out blurry because they filled only
rem a little of the game window; the capture tool now zooms the camera in on anything small.
rem Big objects come out the same as before. After a crash it carries on where it stopped.
rem With two PCs set up (Set_Up_This_PC.bat) each does its half. It takes several hours:
rem leave the PC alone while it runs, and turn off Discord/Windows notifications.
cd /d "%~dp0..\..\.."
echo This photographs all gear, weapons and clothing again and uploads the pictures.
echo Close this window to cancel.
pause
python tools\object-search\studio\run_batch.py 5000 --only Gear,Weapons,Characters --redo --push
pause
