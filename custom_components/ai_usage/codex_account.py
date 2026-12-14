"""Codex account connection device model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(slots=True)
class CodexAccountConnection:
    """State for an internally collected Codex account."""

    account_id: str
    account_label: str
    plan_type: str = "unknown"
    auth_status: str = "not_authenticated"
    collection_method: str = "codex_account_connection"
    last_success: datetime | None = None
    last_error: str | None = None
