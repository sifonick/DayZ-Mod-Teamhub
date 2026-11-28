@echo off
rem Starts Patch Atlas Studio offline, in a window (needed for automatic screenshots).
rem Works when this mod is in DayZ\!Workshop\ (Steam) or next to DayZ_x64.exe's folder.
setlocal
set "MODDIR=%~dp0"
if "%MODDIR:~-1%"=="\" set "MODDIR=%MODDIR:~0,-1%"

if not exist "%MODDIR%\addons\pa_studio.pbo" (
  echo This copy of the mod has no addons\pa_studio.pbo:
  echo   "%MODDIR%"
  echo Pack source\pa_studio into this folder's addons with Addon Builder, or run the
  echo Start_PA_Studio.bat that sits next to the packed pa_studio.pbo.
  pause
  exit /b 1
)

set "DAYZ="
if exist "%MODDIR%\..\..\DayZ_x64.exe" set "DAYZ=%MODDIR%\..\.."
if not defined DAYZ if exist "%MODDIR%\..\DayZ_x64.exe" set "DAYZ=%MODDIR%\.."
if not defined DAYZ if exist "C:\Program Files (x86)\Steam\steamapps\common\DayZ\DayZ_x64.exe" set "DAYZ=C:\Program Files (x86)\Steam\steamapps\common\DayZ"
if not defined DAYZ (
  echo Could not find DayZ_x64.exe. Edit this file and set DAYZ to your DayZ folder.
  pause
  exit /b 1
)

rem Also load the Patch Atlas class pack if it is next to this mod (needed for PA_ objects).
set "MODS=%MODDIR%"
for %%O in ("%MODDIR%\..\@PatchAtlas_Objects" "%MODDIR%\..\@PatchAtlas Objects") do (
  if exist "%%~O\addons" set "MODS=%MODDIR%;%%~fO"
)

echo Starting Patch Atlas Studio with mods: %MODS%
start "" "%DAYZ%\DayZ_x64.exe" "-mission=%MODDIR%\missions\PAStudio.pa_studio" "-mod=%MODS%" -window -nosplash -nopause -skipIntro
endlocal
