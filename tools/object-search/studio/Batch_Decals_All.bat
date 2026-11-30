@echo off
rem Photographs EVERY decal again the decal way (on the concrete wall, facing the camera), even the
rem ones already done, then adds them to the Object Finder and uploads to GitHub. Includes anything
rem you marked with "Mark as decal" on the Object Finder or listed in use_decal_mode.txt.
rem If the game crashes it restarts and carries on with the decals this run hasn't done yet.
rem A decal that comes out blank keeps its old picture. This PC does them all, even with two PCs set up.
rem Leave the PC alone while it runs: anything covering the DayZ window ends up in the pictures.
cd /d "%~dp0..\..\.."
echo This photographs every decal again and uploads the pictures. Close this window to cancel.
pause
python tools\object-search\studio\run_batch.py 1000 --decals --all-decals --one-pc --push
pause
