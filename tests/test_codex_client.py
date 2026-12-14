"""Tests for Codex authentication and usage client helpers."""

from __future__ import annotations

import base64
from http import HTTPStatus
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.ai_usage.codex_auth import CodexAuth
from custom_components.ai_usage.codex_client import (
    CodexApiError,
    CodexClient,
    CodexOAuthState,
)


def _client(body: object, *, status: int = 200) -> tuple[CodexClient, Mock]:
    response = SimpleNamespace(status=status, json=AsyncMock(return_value=body))
    context = AsyncMock()
    context.__aenter__.return_value = response
    session = SimpleNamespace(
        post=Mock(return_value=context), get=Mock(return_value=context)
    )
    return CodexClient(session), session


def _id_token(claims: dict) -> str:
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


def test_oauth_state_builds_pkce_authorization_url():
    oauth = CodexOAuthState.create("http://127.0.0.1:1455/auth/callback")

    url = oauth.authorization_url()

    assert "auth.openai.com/oauth/authorize" in url
    assert "code_challenge_method=S256" in url
    assert f"state={oauth.state}" in url
    assert "redirect_uri=http%3A%2F%2F127.0.0.1%3A1455%2Fauth%2Fcallback" in url


def test_oauth_state_uses_s256_challenge():
    oauth = CodexOAuthState("state", "verifier")

    assert oauth.code_challenge == "iMnq5o6zALKXGivsnlom_0F5_WYda32GHkxlV7mq7hQ"


async def test_exchange_code_extracts_account_and_sends_pkce_verifier() -> None:
    client, session = _client(
        {
            "access_token": "access",
            "refresh_token": "refresh",
            "id_token": _id_token(
                {"https://api.openai.com/auth": {"chatgpt_account_id": "acct-123"}}
            ),
        }
    )

    auth = await client.exchange_code(CodexOAuthState("state", "verifier"), "code")

    assert auth == CodexAuth("access", "refresh", "acct-123")
    assert session.post.call_args.kwargs["data"]["code_verifier"] == "verifier"


@pytest.mark.parametrize(
    ("body", "status", "message"),
    [
        ({}, 401, "exchange failed"),
        ([], 200, "must be an object"),
        ({"access_token": "access"}, 200, "did not contain tokens"),
    ],
)
async def test_exchange_code_rejects_bad_token_responses(
    body: object, status: int, message: str
) -> None:
    client, _session = _client(body, status=status)

    with pytest.raises(CodexApiError, match=message) as error:
        await client.exchange_code(CodexOAuthState("state", "verifier"), "code")
    if status == HTTPStatus.UNAUTHORIZED:
        assert error.value.status == HTTPStatus.UNAUTHORIZED


async def test_refresh_keeps_existing_refresh_token_when_not_rotated() -> None:
    client, session = _client({"access_token": "new-access"})

    auth = await client.refresh(CodexAuth("old-access", "old-refresh", "acct"))

    assert auth == CodexAuth("new-access", "old-refresh", "acct")
    assert session.post.call_args.kwargs["data"]["grant_type"] == "refresh_token"


@pytest.mark.parametrize("body,status", [([], 200), ({}, 401)])
async def test_refresh_rejects_bad_responses(body: object, status: int) -> None:
    client, _session = _client(body, status=status)

    with pytest.raises(CodexApiError):
        await client.refresh(CodexAuth("old-access", "old-refresh", "acct"))


async def test_fetch_usage_includes_account_header_and_returns_windows() -> None:
    payload = {"rate_limit": {"primary_window": {"used_percent": 25}}}
    client, session = _client(payload)

    assert await client.fetch_usage(CodexAuth("access", "refresh", "acct")) == payload
    assert session.get.call_args.kwargs["headers"]["chatgpt-account-id"] == "acct"


async def test_fetch_rate_limit_reset_credits_includes_account_header() -> None:
    payload = {"available_count": 1, "credits": [{"status": "available"}]}
    client, session = _client(payload)

    assert (
        await client.fetch_rate_limit_reset_credits(
            CodexAuth("access", "refresh", "acct")
        )
        == payload
    )
    assert "rate-limit-reset-credits" in session.get.call_args.args[0]
    assert session.get.call_args.kwargs["headers"]["chatgpt-account-id"] == "acct"


@pytest.mark.parametrize("body,status", [([], 200), ({}, 503)])
async def test_fetch_usage_rejects_bad_responses(body: object, status: int) -> None:
    client, _session = _client(body, status=status)

    with pytest.raises(CodexApiError):
        await client.fetch_usage(CodexAuth("access", "refresh", None))
