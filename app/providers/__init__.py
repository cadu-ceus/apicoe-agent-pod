"""Pluggable LLM providers.

Each provider exposes `call_json(model, system, user_content, schema, effort, max_tokens) -> dict`
and must return an object matching the JSON schema. Anthropic is the default and primary provider.

To add another provider (for example Azure OpenAI or a local model server), write a module with the
same `call_json` function, add it to PROVIDERS below, then pick it per agent in the Settings panel.
"""
from __future__ import annotations

import os
import shutil

from ..mock import mock_from_schema
from .base import LLMError
from . import anthropic_provider, claude_code_provider

PROVIDERS = {
    "anthropic": anthropic_provider.call_json,
    # Personal testing only: uses your Claude Pro/Max plan through the Claude Code CLI.
    "claude_code": claude_code_provider.call_json,
}


def call_json(*, provider: str, model: str, system: str, user_content, schema: dict,
              effort: str = "high", max_tokens: int = 64000) -> dict:
    if os.getenv("MOCK_LLM") == "1":
        return mock_from_schema(schema)
    if provider == "anthropic" and not anthropic_provider.has_credentials():
        # No API key: use the Claude Code CLI (your Claude plan) when it's installed.
        if os.getenv("CLAUDE_CODE_BIN") or shutil.which("claude"):
            provider = "claude_code"
        else:
            raise LLMError("No Anthropic API key is set. Add ANTHROPIC_API_KEY to your .env file, or install "
                           "Claude Code, sign in with your Claude plan, and set LLM_PROVIDER=claude_code.")
    fn = PROVIDERS.get(provider)
    if fn is None:
        raise LLMError(f"Unknown model provider '{provider}'.")
    return fn(model=model, system=system, user_content=user_content, schema=schema,
              effort=effort, max_tokens=max_tokens)


__all__ = ["LLMError", "PROVIDERS", "call_json"]
