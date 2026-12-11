@echo off
REM ------------------------------------------------------------------
REM Run: start the FastAPI + Uvicorn server.
REM Open http://127.0.0.1:8000 in a browser.
REM ------------------------------------------------------------------
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo No virtual environment found. Run setup.bat first.
    exit /b 1
)

echo Starting Cost-Aware ETF Rebalancing System...
echo   URL: http://127.0.0.1:8000
echo   API docs: http://127.0.0.1:8000/docs
echo   Press Ctrl+C to stop.
echo.

".venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
endlocal
