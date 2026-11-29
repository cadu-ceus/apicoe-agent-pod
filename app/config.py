"""Settings, read from environment variables or a .env file in the project root."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data")).resolve()
TEMPLATES_DIR = ROOT / "templates"

DEFAULT_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
MODELS = {
    "delivery_manager": os.getenv("DELIVERY_MANAGER_MODEL", DEFAULT_MODEL),
    "functional_analyst": os.getenv("FUNCTIONAL_ANALYST_MODEL", DEFAULT_MODEL),
    "apigee_developer": os.getenv("APIGEE_DEVELOPER_MODEL", DEFAULT_MODEL),
}
EFFORT = os.getenv("CLAUDE_EFFORT", "high")
PROVIDER = os.getenv("LLM_PROVIDER", "anthropic")

DATA_DIR.mkdir(parents=True, exist_ok=True)
