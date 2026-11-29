"""Anthropic Claude API provider (the default). Returns schema-valid JSON via structured outputs."""
from __future__ import annotations

import json
import os

import anthropic

from .base import LLMError

_client: anthropic.Anthropic | None = None

# Models that support server-side refusal fallbacks.
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1"}


def has_credentials() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY", "").strip() or os.getenv("ANTHROPIC_AUTH_TOKEN", "").strip())


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        # Reads ANTHROPIC_API_KEY from the environment (.env is loaded in config.py).
        _client = anthropic.Anthropic()
    return _client


def call_json(*, model: str, system: str, user_content: list | str, schema: dict,
              effort: str = "high", max_tokens: int = 64000) -> dict:
    """Run one Claude request and return the JSON object that matches `schema`.

    Streams under the hood so long documents don't hit HTTP timeouts.
    """
    params = dict(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user_content}],
        output_config={
            "effort": effort,
            "format": {"type": "json_schema", "schema": schema},
        },
    )
    if not has_credentials():
        raise LLMError("No Anthropic API key is set. Add ANTHROPIC_API_KEY to your .env file and restart the app.")
    client = _get_client()
    try:
        if os.getenv("DISABLE_FALLBACKS") == "1" or model not in FALLBACK_MODELS:
            with client.messages.stream(**params) as stream:
                msg = stream.get_final_message()
        else:
            # On a safety decline the API re-runs the request on a fallback model.
            with client.beta.messages.stream(
                **params,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                msg = stream.get_final_message()
    except anthropic.AuthenticationError as e:
        raise LLMError("Claude rejected the API key. Check ANTHROPIC_API_KEY in your .env file.") from e
    except anthropic.RateLimitError as e:
        raise LLMError("Claude rate limit reached. Wait a minute and try again.") from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"Claude API error {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise LLMError("Could not reach the Claude API. Check your network or proxy.") from e

    if msg.stop_reason == "refusal":
        raise LLMError("Claude declined this request.")
    if msg.stop_reason == "max_tokens":
        raise LLMError("The output was too long and got cut off. Try splitting the inputs.")

    text = "".join(b.text for b in msg.content if b.type == "text")
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise LLMError("Claude returned output that was not valid JSON.") from e
