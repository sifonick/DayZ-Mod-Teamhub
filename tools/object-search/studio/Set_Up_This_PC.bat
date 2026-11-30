@echo off
rem Run this once on each PC that takes studio pictures, so two PCs never photograph the
rem same object. Each PC gets its own fixed half of the objects (worked out from their names),
rem and every Batch_*.bat then only does that half - the PCs can run at the same time.
setlocal
cd /d "%~dp0..\..\.."
echo How many PCs take studio pictures? (1 = just this one)
set /p N=Number of PCs: 
if "%N%"=="1" (
  python tools\object-search\studio\pc_share.py 1 1
  goto done
)
echo Which one is this PC? Give each PC a different number, from 1 to %N%.
set /p K=This PC is number: 
python tools\object-search\studio\pc_share.py %K% %N%
:done
echo.
echo Saved. This only applies to this PC; run it on the other PC too with its own number.
pause
