@echo off
rem Use after GitHub Desktop said "Unable to pull when changes are present" and you clicked
rem "Stash changes and continue". Do NOT restore the stash in Desktop; run this instead. It takes
rem the last batch's new pictures and log lines back out of the stash, remakes the cut-outs and
rem catalogue, and uploads. Needs Git for Windows (command line).
cd /d "%~dp0..\..\.."
where git >NUL 2>NUL || (echo Git is not installed on the command line. Install Git for Windows from https://git-scm.com/download/win first. & pause & exit /b 1)
python tools\object-search\studio\restore_stash.py
pause
