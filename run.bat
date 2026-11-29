@echo off
REM Start the APICOE Agent Pod POC on http://localhost:8000
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv || python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
if not exist .env (
  copy .env.example .env >nul
  echo Created .env - add your ANTHROPIC_API_KEY to it (or set LLM_PROVIDER=claude_code to use your Claude plan), then run this again.
  exit /b 1
)
echo Open http://localhost:8000
uvicorn app.main:app --host 127.0.0.1 --port 8000
