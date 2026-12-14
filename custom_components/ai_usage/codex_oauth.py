"""Home Assistant OAuth implementation for Codex accounts."""

from __future__ import annotations

import base64
from datetime import UTC, datetime
import json
import logging
import time
from typing import Any

from homeassistant.helpers.config_entry_oauth2_flow import (
    LocalOAuth2ImplementationWithPkce,
)

from .codex_client import (
    CODEX_AUTH_URL,
    CODEX_CLIENT_ID,
    CODEX_REDIRECT_URI,
    CODEX_TOKEN_URL,
)

_LOGGER = logging.getLogger(__name__)


class CodexOAuthImplementation(LocalOAuth2ImplementationWithPkce):
    """Authenticate a ChatGPT subscription using the Codex OAuth flow."""

    def __init__(self, hass) -> None:
        super().__init__(
            hass=hass,
            domain="codex_account_connection",
            client_id=CODEX_CLIENT_ID,
            authorize_url=CODEX_AUTH_URL,
            token_url=CODEX_TOKEN_URL,
            code_verifier_length=128,
        )

    @property
    def name(self) -> str:
        """Return the user-facing implementation name."""
        return "Codex Account Connection"

    @property
    def redirect_uri(self) -> str:
        """Use the loopback callback registered for the Codex OAuth client."""
        return CODEX_REDIRECT_URI

    @property
    def extra_authorize_data(self) -> dict[str, Any]:
        """Return Codex-specific authorization parameters."""
        return {
            **super().extra_authorize_data,
            "scope": (
                "openid profile email offline_access "
                "api.connectors.read api.connectors.invoke"
            ),
            "id_token_add_organizations": "true",
            "codex_cli_simplified_flow": "true",
            "originator": "codex_cli_rs",
        }

    async def async_resolve_external_data(self, external_data: Any) -> dict:
        """Exchange the authorization code and normalize token metadata."""
        token = await super().async_resolve_external_data(external_data)
        return _normalize_token(token)

    async def async_refresh_token(self, token: dict) -> dict:
        """Refresh a Codex token even when expires_in is omitted."""
        new_token = await self._async_refresh_token(token)
        merged = {**token, **new_token}
        expires_in = _expires_in_from_id_token(merged.get("id_token")) or 3600
        merged["expires_in"] = expires_in
        merged["expires_at"] = time.time() + expires_in
        merged.pop("id_token", None)
        return merged


def _normalize_token(token: dict[str, Any]) -> dict[str, Any]:
    """Add expiry/account metadata and remove unnecessary identity tokens."""
    normalized = dict(token)
    expires_in = _expires_in_from_id_token(normalized.get("id_token")) or 3600
    normalized["expires_in"] = expires_in
    normalized["expires_at"] = time.time() + expires_in

    claims = _id_token_claims(normalized.get("id_token"))
    auth_claims = claims.get("https://api.openai.com/auth")
    account_id = (
        auth_claims.get("chatgpt_account_id")
        if isinstance(auth_claims, dict)
        else claims.get("chatgpt_account_id")
    )
    if isinstance(account_id, str) and account_id:
        normalized["account_id"] = account_id
    email = claims.get("email")
    if isinstance(email, str) and email:
        normalized["email"] = email
    normalized.pop("id_token", None)
    return normalized


def _id_token_claims(value: object) -> dict[str, Any]:
    """Decode unverified identity claims for display metadata only."""
    if not isinstance(value, str) or value.count(".") != 2:  # noqa: PLR2004
        return {}
    try:
        encoded = value.split(".")[1]
        encoded += "=" * (-len(encoded) % 4)

        return json.loads(base64.urlsafe_b64decode(encoded).decode())
    except ValueError, UnicodeError, json.JSONDecodeError:
        _LOGGER.debug("Codex ID token did not contain readable claims")
        return {}


def _expires_in_from_id_token(value: object) -> int | None:
    """Derive a bounded token lifetime from the ID token expiration claim."""
    exp = _id_token_claims(value).get("exp")
    if not isinstance(exp, (int, float)):
        return None
    remaining = int(exp - datetime.now(UTC).timestamp())
    return max(60, remaining)
