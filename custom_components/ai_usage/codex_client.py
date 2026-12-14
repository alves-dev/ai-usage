"""Codex ChatGPT OAuth and usage API client."""

from __future__ import annotations

import base64
from collections.abc import Mapping
from dataclasses import dataclass
import hashlib
from http import HTTPStatus
import json
import secrets
from typing import Any
from urllib.parse import urlencode

import aiohttp

from .codex_auth import CodexAuth, CodexAuthError

CODEX_AUTH_URL = "https://auth.openai.com/oauth/authorize"
CODEX_TOKEN_URL = "https://auth.openai.com/oauth/token"
CODEX_USAGE_URL = "https://chatgpt.com/backend-api/wham/usage"
CODEX_RATE_LIMIT_RESET_CREDITS_URL = (
    "https://chatgpt.com/backend-api/wham/rate-limit-reset-credits"
)
CODEX_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
CODEX_REDIRECT_URI = "http://127.0.0.1:1455/auth/callback"


class CodexApiError(RuntimeError):
    """Raised when the Codex backend cannot be queried."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True, slots=True)
class CodexOAuthState:
    """State required to complete a PKCE authorization flow."""

    state: str
    code_verifier: str
    redirect_uri: str = CODEX_REDIRECT_URI

    @classmethod
    def create(cls, redirect_uri: str = CODEX_REDIRECT_URI) -> CodexOAuthState:
        return cls(
            state=secrets.token_urlsafe(32),
            code_verifier=secrets.token_urlsafe(64),
            redirect_uri=redirect_uri,
        )

    @property
    def code_challenge(self) -> str:
        digest = hashlib.sha256(self.code_verifier.encode()).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()

    def authorization_url(self) -> str:
        params = {
            "client_id": CODEX_CLIENT_ID,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": (
                "openid profile email offline_access "
                "api.connectors.read api.connectors.invoke"
            ),
            "code_challenge": self.code_challenge,
            "code_challenge_method": "S256",
            "id_token_add_organizations": "true",
            "state": self.state,
            "codex_cli_simplified_flow": "true",
            "originator": "codex_cli_rs",
        }
        return f"{CODEX_AUTH_URL}?{urlencode(params)}"


class CodexClient:
    """Small async client for Codex ChatGPT authentication and usage."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session

    async def exchange_code(self, oauth: CodexOAuthState, code: str) -> CodexAuth:
        payload = {
            "grant_type": "authorization_code",
            "client_id": CODEX_CLIENT_ID,
            "code": code,
            "redirect_uri": oauth.redirect_uri,
            "code_verifier": oauth.code_verifier,
        }
        async with self._session.post(
            CODEX_TOKEN_URL,
            data=payload,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as response:
            body = await _read_json(response)
            if response.status >= HTTPStatus.BAD_REQUEST:
                raise CodexApiError(
                    "Codex OAuth token exchange failed",
                    status=response.status,
                )

        if not isinstance(body, Mapping):
            raise CodexApiError("Codex OAuth response must be an object")
        try:
            return CodexAuth(
                access_token=_required_token(body, "access_token"),
                refresh_token=_required_token(body, "refresh_token"),
                account_id=_account_id_from_id_token(body.get("id_token")),
            )
        except CodexAuthError as err:
            raise CodexApiError("Codex OAuth response did not contain tokens") from err

    async def refresh(self, auth: CodexAuth) -> CodexAuth:
        payload = {
            "grant_type": "refresh_token",
            "client_id": CODEX_CLIENT_ID,
            "refresh_token": auth.refresh_token,
        }
        async with self._session.post(
            CODEX_TOKEN_URL,
            data=payload,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as response:
            body = await _read_json(response)
            if response.status >= HTTPStatus.BAD_REQUEST:
                raise CodexApiError(
                    "Codex token refresh failed",
                    status=response.status,
                )

        if not isinstance(body, Mapping):
            raise CodexApiError("Codex token refresh response must be an object")
        return CodexAuth(
            access_token=_required_token(body, "access_token"),
            refresh_token=_optional_string(body, "refresh_token") or auth.refresh_token,
            account_id=auth.account_id,
        )

    async def fetch_usage(self, auth: CodexAuth) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {auth.access_token}",
            "Accept": "application/json",
            "User-Agent": "ai-usage-home-assistant",
        }
        if auth.account_id:
            headers["chatgpt-account-id"] = auth.account_id

        async with self._session.get(
            CODEX_USAGE_URL,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as response:
            body = await _read_json(response)
            if response.status >= HTTPStatus.BAD_REQUEST:
                raise CodexApiError(
                    "Codex usage request failed",
                    status=response.status,
                )

        if not isinstance(body, dict):
            raise CodexApiError("Codex usage response must be an object")
        return body

    async def fetch_rate_limit_reset_credits(self, auth: CodexAuth) -> dict[str, Any]:
        """Fetch the available banked usage limit resets for a Codex account."""
        headers = {
            "Authorization": f"Bearer {auth.access_token}",
            "Accept": "application/json",
            "User-Agent": "ai-usage-home-assistant",
        }
        if auth.account_id:
            headers["chatgpt-account-id"] = auth.account_id

        async with self._session.get(
            CODEX_RATE_LIMIT_RESET_CREDITS_URL,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as response:
            body = await _read_json(response)
            if response.status >= HTTPStatus.BAD_REQUEST:
                raise CodexApiError(
                    "Codex rate limit reset credits request failed",
                    status=response.status,
                )

        if not isinstance(body, dict):
            raise CodexApiError("Codex reset credits response must be an object")
        return body


async def _read_json(response: aiohttp.ClientResponse) -> object:
    try:
        return await response.json(content_type=None)
    except (aiohttp.ContentTypeError, json.JSONDecodeError) as err:
        raise CodexApiError(
            "Codex returned invalid JSON", status=response.status
        ) from err


def _account_id_from_id_token(value: object) -> str | None:
    if not isinstance(value, str) or value.count(".") != 2:  # noqa: PLR2004
        return None
    try:
        encoded = value.split(".")[1]
        encoded += "=" * (-len(encoded) % 4)
        claims = json.loads(base64.urlsafe_b64decode(encoded).decode())
    except ValueError, UnicodeError, json.JSONDecodeError:
        return None
    if not isinstance(claims, dict):
        return None
    auth_claims = claims.get("https://api.openai.com/auth")
    if isinstance(auth_claims, Mapping):
        account_id = _optional_string(auth_claims, "chatgpt_account_id")
        if account_id:
            return account_id
    return _optional_string(claims, "chatgpt_account_id")


def _required_token(data: Mapping[str, object], key: str) -> str:
    value = _optional_string(data, key)
    if value is None:
        raise CodexAuthError(f"Codex response is missing {key}")
    return value


def _optional_string(data: Mapping[str, object], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    return value.strip() if isinstance(value, str) and value.strip() else None
