@echo off
REM Double-click this file to set up the project in this folder.
REM It runs setup.ps1 (bypassing the script execution policy) and keeps the window open.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
echo.
if errorlevel 1 (echo Setup FAILED - see the messages above.) else (echo Setup finished successfully.)
pause
