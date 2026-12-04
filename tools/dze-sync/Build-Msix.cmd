@echo off
rem Builds the Microsoft Store package (build\PatchAtlasDzeSync_<version>_x64.msix) from dze_sync_app.py.
rem Needs Python and the Windows SDK. Fill in msix\msix.json (your Store identity) before the first build.
rem The ordinary GitHub .exe is still built by Build-Exe.cmd; this doesn't change it.
setlocal
cd /d "%~dp0"
where python >NUL 2>NUL || (echo Python isn't installed. Get it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^). & pause & exit /b 1)
echo Installing the build tools (one time)...
python -m pip install --upgrade --quiet pyinstaller Pillow || (echo Couldn't install PyInstaller. & pause & exit /b 1)
python build_msix.py
pause
