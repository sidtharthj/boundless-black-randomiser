@echo off
REM Starts the Soul Link tracker (host only). First run asks for your randomized ROM
REM and a room password, then remembers them (tracker\data\host.json).
title Soul Link Tracker
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
    echo Python was not found. Install Python 3 from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH".
    pause
    exit /b 1
)
python -m tracker.server %*
pause
