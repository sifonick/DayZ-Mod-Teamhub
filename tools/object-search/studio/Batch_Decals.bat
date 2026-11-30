@echo off
rem Photographs every decal (road markings, damage, stains, graffiti, sign decals) turned to face
rem the camera, so they show properly against the plain studio background instead of edge-on.
rem Each decal gets two pictures, one per face; the see-through face comes back blank and is
rem dropped. Retakes the decals already photographed edge-on, then adds them to the Object
rem Finder and uploads to GitHub. With two PCs set up (Set_Up_This_PC.bat) each does its half.
rem Leave the PC alone while it runs: anything covering the DayZ window ends up in the pictures.
cd /d "%~dp0..\..\.."
python tools\object-search\studio\run_batch.py 300 --decals --push
pause
