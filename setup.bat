
@echo off
REM Setup project using Python 3.12
setlocal
cd /d "%~dp0"

REM Prefer the Windows Python launcher
where py >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_CMD=py -3.12"
) else (
    set "PYTHON_CMD=python"
)

echo Checking Python installation...
%PYTHON_CMD% --version
if errorlevel 1 (
    echo ERROR: Python 3.12 is required.
    echo Please install Python 3.12 and try again.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/2] Creating virtual environment...
    %PYTHON_CMD% -m venv .venv
    if errorlevel 1 exit /b 1
) else (
    echo [1/2] Virtual environment already exists.
)

echo [2/2] Installing requirements...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 exit /b 1

echo.
echo Setup complete. Start the application with run.bat
endlocal
