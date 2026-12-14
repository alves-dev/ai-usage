"""Tests for directly connected Codex account state."""

from __future__ import annotations

from datetime import UTC, datetime

from custom_components.ai_usage.codex_account import CodexAccountConnection


def test_codex_account_connection_defaults_and_refresh_state() -> None:
    account = CodexAccountConnection(
        account_id="account-1",
        account_label="Codex account",
    )
    assert account.plan_type == "unknown"
    assert account.auth_status == "not_authenticated"
    assert account.collection_method == "codex_account_connection"
    assert account.last_success is None
    assert account.last_error is None

    refreshed_at = datetime(2026, 12, 14, tzinfo=UTC)
    account.plan_type = "plus"
    account.auth_status = "authenticated"
    account.last_success = refreshed_at
    account.last_error = None
    assert account.account_id == "account-1"
    assert account.account_label == "Codex account"
    assert account.plan_type == "plus"
    assert account.auth_status == "authenticated"
    assert account.last_success == refreshed_at
