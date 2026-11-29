#!/usr/bin/env bash
# Start the APICOE Agent Pod POC on http://localhost:8000
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
. .venv/bin/activate
pip install -q -r requirements.txt
[ -f .env ] || { cp .env.example .env; echo "Created .env - add your ANTHROPIC_API_KEY to it (or set LLM_PROVIDER=claude_code to use your Claude plan), then run this again."; exit 1; }
echo "Open http://localhost:8000"
exec uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
