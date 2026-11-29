"""Per-agent model settings, editable from the app's Settings panel (saved to data/settings.json).

Defaults come from .env. The provider is pluggable (see app/providers/); Anthropic is the default.
"""
from __future__ import annotations

import json

from .config import DATA_DIR, EFFORT, MODELS, PROVIDER

FILE = DATA_DIR / "settings.json"

CLAUDE_MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
EFFORTS = ["low", "medium", "high", "xhigh", "max"]


def defaults() -> dict:
    return {
        "apigee_platform": "Apigee X",
        "agents": {role: {"provider": PROVIDER, "model": model, "effort": EFFORT}
                   for role, model in MODELS.items()},
    }


def load() -> dict:
    s = defaults()
    if FILE.exists():
        saved = json.loads(FILE.read_text(encoding="utf-8"))
        s["apigee_platform"] = saved.get("apigee_platform", s["apigee_platform"])
        for role, cfg in saved.get("agents", {}).items():
            if role in s["agents"]:
                s["agents"][role].update({k: v for k, v in cfg.items() if k in ("provider", "model", "effort")})
    return s


def save(new: dict) -> dict:
    from .providers import PROVIDERS

    s = load()
    if new.get("apigee_platform"):
        s["apigee_platform"] = str(new["apigee_platform"])[:60]
    for role, cfg in (new.get("agents") or {}).items():
        if role not in s["agents"]:
            continue
        if cfg.get("provider") and cfg["provider"] not in PROVIDERS:
            raise ValueError(f"Unknown provider {cfg['provider']}")
        if cfg.get("effort") and cfg["effort"] not in EFFORTS:
            raise ValueError(f"Unknown effort {cfg['effort']}")
        s["agents"][role].update({k: str(v).strip() for k, v in cfg.items()
                                  if k in ("provider", "model", "effort") and v})
    FILE.write_text(json.dumps(s, indent=2), encoding="utf-8")
    return s
