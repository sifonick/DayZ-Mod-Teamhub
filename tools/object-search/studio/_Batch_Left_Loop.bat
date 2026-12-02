@echo off
rem Shared loop for the Batch_Left_*.bat files: photographs the objects in the given categories
rem that have no studio picture yet, 200 at a time, uploading after each batch, until none are
rem left. Run one of the Batch_Left_*.bat files rather than this one.
rem To stop: create STOP.txt in this folder; the run finishes the batch it is on and stops.
set "CATS=%~1"
setlocal
set "HERE=%~dp0"
cd /d "%~dp0..\..\.."
if exist "%HERE%STOP.txt" del "%HERE%STOP.txt"
set BATCH=0
set FAILS=0
:loop
if exist "%HERE%STOP.txt" goto stopped
set /a BATCH+=1
echo.
echo ==================== Batch %BATCH% (%DATE% %TIME:~0,5%) ====================
python tools\object-search\studio\run_batch.py 200 --only "%CATS%" --push
set RC=%ERRORLEVEL%
rem 10 = nothing left, 11 = the studio reported nothing at all, 12 = upload failed (pictures kept)
if %RC% EQU 10 goto done
if %RC% EQU 11 goto noprogress
if %RC% NEQ 0 goto failed
set FAILS=0
goto loop
:failed
set /a FAILS+=1
if %FAILS% GEQ 3 goto gaveup
echo The batch stopped with an error. Trying again in 30 seconds...
timeout /t 30 /nobreak >NUL
goto loop
:noprogress
echo The studio didn't report a single object in that batch, so the run has stopped.
echo Check that DayZ starts and shows objects (see %%LOCALAPPDATA%%\DayZ\pa_studio_log.txt).
goto end
:done
echo.
echo Everything in these categories has now been tried on this PC. Finished after %BATCH% batches.
echo Objects that wouldn't spawn or came back blank keep their older picture.
echo (With two PCs set up, the other PC may still be working on its half.)
goto end
:stopped
del "%HERE%STOP.txt"
echo.
echo Stopped because STOP.txt was found. Run this again to carry on where it left off.
goto end
:gaveup
echo.
echo Three batches in a row stopped with an error, so the run has stopped. Send Claude a screenshot.
:end
pause
