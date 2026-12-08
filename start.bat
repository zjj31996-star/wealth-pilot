@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment and installing dependencies...
    python -m venv .venv
    .venv\Scripts\pip.exe install -r requirements.txt
)
echo Starting WealthPilot at http://127.0.0.1:8899 ...
.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8899 --reload
pause
