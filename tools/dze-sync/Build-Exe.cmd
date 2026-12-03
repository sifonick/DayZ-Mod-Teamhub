@echo off
rem Builds PatchAtlasDzeSync.exe (one file, no console window, Patch Atlas logo and colours)
rem from dze_sync_app.py. Needs Python on this PC. The finished .exe is put next to this file.
rem To use a different logo, drop a picture next to this file and drag it onto Build-Exe.cmd.
setlocal
cd /d "%~dp0"
where python >NUL 2>NUL || (echo Python isn't installed. Get it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^). & pause & exit /b 1)
echo Installing the build tools (one time)...
python -m pip install --upgrade --quiet pyinstaller Pillow || (echo Couldn't install PyInstaller. & pause & exit /b 1)
echo Making the Patch Atlas icon and header...
python make_brand.py %1
set "BRAND="
if exist "brand\app.ico" set BRAND=--icon "%~dp0brand\app.ico" --add-data "%~dp0brand;brand"
echo Building...
python -m PyInstaller --noconfirm --onefile --windowed --name PatchAtlasDzeSync %BRAND% ^
  --distpath "%~dp0." --workpath "%TEMP%\pa-dze-build" --specpath "%TEMP%\pa-dze-build" dze_sync_app.py
if errorlevel 1 (echo The build failed; send Claude a screenshot. & pause & exit /b 1)
echo.
echo Done: %~dp0PatchAtlasDzeSync.exe
echo Double-click it to set up your folders, community ID and sync key.
pause
