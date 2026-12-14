"""Codex Account Connection provider metadata."""

from __future__ import annotations

from ..const import PROVIDER_CODEX_ACCOUNT
from ..models import ProviderMetadata
from .base import ProviderPayloadHandler


class CodexAccountPayloadHandler(ProviderPayloadHandler):
    """Expose metadata for internally collected Codex accounts."""

    provider = PROVIDER_CODEX_ACCOUNT
    metadata = ProviderMetadata(
        provider=PROVIDER_CODEX_ACCOUNT,
        provider_name="Codex Account Connection",
        manufacturer="OpenAI",
        model="Codex Account Connection",
        configuration_url="https://chatgpt.com/codex/settings/usage",
    )
