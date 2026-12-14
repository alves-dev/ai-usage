"""Codex ChatGPT authentication models and parsing helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class CodexAuthError(ValueError):
    """Raised when Codex authentication data is invalid or unsupported."""


@dataclass(frozen=True, slots=True)
class CodexAuth:
    """Credentials required to call the ChatGPT Codex backend."""

    access_token: str
    refresh_token: str
    account_id: str | None = None


def parse_codex_auth(data: object) -> CodexAuth:
    """Parse the Codex CLI ChatGPT auth shape without exposing secrets."""
    if not isinstance(data, dict):
        raise CodexAuthError("Codex auth must be a JSON object")

    if data.get("auth_mode") not in (None, "chatgpt"):
        raise CodexAuthError("only ChatGPT-managed Codex authentication is supported")

    tokens = data.get("tokens")
    if not isinstance(tokens, dict):
        raise CodexAuthError("Codex auth does not contain tokens")

    access_token = _required_string(tokens, "access_token")
    refresh_token = _required_string(tokens, "refresh_token")
    account_id = _optional_string(tokens, "account_id")
    return CodexAuth(access_token, refresh_token, account_id)


def _required_string(data: dict[str, Any], key: str) -> str:
    value = _optional_string(data, key)
    if value is None:
        raise CodexAuthError(f"Codex auth is missing tokens.{key}")
    return value


def _optional_string(data: dict[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise CodexAuthError(f"Codex auth field {key} must be a non-empty string")
    return value.strip()
