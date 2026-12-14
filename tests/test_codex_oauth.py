"""Tests for Codex OAuth token normalization."""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
import json
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from custom_components.ai_usage.codex_client import CodexOAuthState
from custom_components.ai_usage.codex_oauth import (
    CodexOAuthImplementation,
    _expires_in_from_id_token,
    _id_token_claims,
    _normalize_token,
)

MIN_EXPECTED_EXPIRY = 1100
MAX_EXPECTED_EXPIRY = 1200
DEFAULT_EXPIRY = 3600
MIN_EXPIRY = 60


def _id_token(claims: dict) -> str:
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


def test_token_normalization_extracts_account_and_drops_identity_token() -> None:
    exp = int((datetime.now(UTC) + timedelta(minutes=20)).timestamp())
    token = _id_token(
        {
            "exp": exp,
            "https://api.openai.com/auth": {"chatgpt_account_id": "acct-123"},
            "email": "test@example.invalid",
        }
    )

    normalized = _normalize_token({"access_token": "access", "id_token": token})

    assert normalized["account_id"] == "acct-123"
    assert normalized["email"] == "test@example.invalid"
    assert MIN_EXPECTED_EXPIRY <= normalized["expires_in"] <= MAX_EXPECTED_EXPIRY
    assert "id_token" not in normalized


def test_invalid_identity_token_uses_bounded_default_expiry() -> None:
    normalized = _normalize_token({"id_token": "invalid"})

    assert normalized["expires_in"] == DEFAULT_EXPIRY
    assert "account_id" not in normalized
    assert _id_token_claims("header.!!bad.signature") == {}
    assert _expires_in_from_id_token(_id_token({"exp": "tomorrow"})) is None


def test_codex_authorization_requests_registered_codex_parameters() -> None:
    """The authorize URL should match the parameters accepted by Codex login."""
    query = parse_qs(
        urlparse(CodexOAuthState("state", "verifier").authorization_url()).query
    )

    assert query["originator"] == ["codex_cli_rs"]
    assert query["id_token_add_organizations"] == ["true"]


async def test_refresh_merges_rotated_token_and_removes_identity_claims() -> None:
    implementation = object.__new__(CodexOAuthImplementation)
    new_token = {"access_token": "new", "id_token": _id_token({"exp": 0})}
    with patch.object(
        CodexOAuthImplementation,
        "_async_refresh_token",
        new=AsyncMock(return_value=new_token),
    ):
        refreshed = await implementation.async_refresh_token(
            {"access_token": "old", "refresh_token": "refresh"}
        )

    assert refreshed["access_token"] == "new"
    assert refreshed["refresh_token"] == "refresh"
    assert refreshed["expires_in"] == MIN_EXPIRY
    assert "id_token" not in refreshed
