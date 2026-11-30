@echo off
rem Uploads the Object Finder (page, search data and pictures) to GitHub so Patch Atlas can use it.
rem Double-click it after a batch has finished (batches already upload by themselves).
rem Safe while another PC is uploading too: it gets that PC's pictures first and rebuilds the
rem catalogue from both before uploading.
cd /d "%~dp0..\..\.."
where git >NUL 2>NUL || (echo Git is not installed on the command line. Commit and push from GitHub Desktop instead. & pause & exit /b 1)
python tools\object-search\studio\run_batch.py --upload-only
pause
