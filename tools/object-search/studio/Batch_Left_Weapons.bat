@echo off
rem Photographs the weapons, ammo and attachments (about 350 left); small parts are zoomed in on
rem that have no studio picture yet, uploading after every 200, until none are left.
rem With two PCs set up (Set_Up_This_PC.bat) each does its half. To stop: create STOP.txt in
rem this folder. Leave the PC alone while it runs and turn off Discord/Windows notifications.
call "%~dp0_Batch_Left_Loop.bat" "Weapons"
