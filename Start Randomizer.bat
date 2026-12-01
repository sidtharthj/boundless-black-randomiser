@echo off
REM Opens the Boundless Black 2 Randomizer. Requires Python 3 (python.org).
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
    echo Python was not found.
    echo Either install Python 3 from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^)
    echo or download BB2-Randomizer.exe from the GitHub Releases page instead.
    pause
    exit /b 1
)
start "" pythonw "BB2-Randomizer.pyw"
