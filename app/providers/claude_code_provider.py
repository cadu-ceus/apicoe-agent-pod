"""Claude Code provider: runs the agents through the Claude Code CLI on this computer.

Claude Code can sign in with a Claude Pro or Max plan, so no API key is needed. Intended for personal
POC testing: it counts against your plan's usage limits and won't work for a shared team app.

Setup: install Claude Code, run `claude` once and sign in with your Claude account, then pick
"claude_code" as the provider in the app's Settings panel.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess

from .base import LLMError

TIMEOUT_SECONDS = int(os.getenv("CLAUDE_CODE_TIMEOUT", "1800"))


def _binary() -> str:
    path = os.getenv("CLAUDE_CODE_BIN") or shutil.which("claude")
    if not path:
        raise LLMError("Claude Code isn't installed or isn't on your PATH. Install it, run `claude` once to "
                       "sign in, then try again. You can also set CLAUDE_CODE_BIN in .env to its full path.")
    return path


def call_json(*, model: str, system: str, user_content, schema: dict,
              effort: str = "high", max_tokens: int = 64000) -> dict:
    prompt = user_content if isinstance(user_content, str) else json.dumps(user_content)
    cmd = [
        _binary(), "-p",
        "--output-format", "json",
        "--json-schema", json.dumps(schema),
        "--system-prompt", system,
        "--model", model,
        "--effort", effort,
        "--tools", "",                 # no file, shell or web tools: the agents only write text
        "--strict-mcp-config",         # ignore any MCP servers you have configured
        "--setting-sources", "",       # ignore your Claude Code settings, hooks and CLAUDE.md files
        "--no-session-persistence",
    ]
    env = dict(os.environ)
    # An API key in the environment would make Claude Code bill the API instead of your plan.
    env.pop("ANTHROPIC_API_KEY", None)
    env.pop("ANTHROPIC_AUTH_TOKEN", None)
    try:
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                              timeout=TIMEOUT_SECONDS, env=env)
    except subprocess.TimeoutExpired as e:
        raise LLMError(f"Claude Code took longer than {TIMEOUT_SECONDS // 60} minutes and was stopped.") from e
    except OSError as e:
        raise LLMError(f"Could not start Claude Code: {e}") from e

    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError:
        detail = (proc.stderr or proc.stdout or "").strip()[-500:]
        if "login" in detail.lower() or "auth" in detail.lower():
            raise LLMError("Claude Code isn't signed in. Run `claude` in a terminal and sign in, then try again.")
        raise LLMError(f"Claude Code failed: {detail or 'no output'}")

    if out.get("is_error"):
        msg = out.get("result") or out.get("subtype") or "unknown error"
        if "limit" in str(msg).lower():
            raise LLMError(f"Your Claude plan's usage limit was reached: {msg}")
        raise LLMError(f"Claude Code returned an error: {msg}")
    data = out.get("structured_output")
    if not isinstance(data, dict):
        raise LLMError("Claude Code did not return structured output. Update Claude Code and try again.")
    return data
