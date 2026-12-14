"""Tests for the AI Usage config flow helpers."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.ai_usage.config_flow import (
    CONF_CODEX_ACCOUNTS,
    SUBENTRY_CONNECT_CODEX,
    SUBENTRY_REMOVE_CODEX,
    SUBENTRY_WEBHOOK,
    AIUsageActionSubentryFlow,
    AIUsageConfigFlow,
    _clean_webhook_id,
    _usage_account_id,
    _webhook_schema,
)
from custom_components.ai_usage.const import CONF_WEBHOOK_ID, DOMAIN


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("  webhook_123  ", "webhook_123"),
        ("a" * 8, "a" * 8),
        ("a" * 128, "a" * 128),
        (None, None),
        (123, None),
        ("short", None),
        ("has spaces", None),
        ("has/slash", None),
        ("a" * 129, None),
    ],
)
def test_clean_webhook_id(value: object, expected: str | None) -> None:
    """Webhook IDs should be normalized and constrained to safe characters."""
    assert _clean_webhook_id(value) == expected


def test_webhook_schema_requires_id() -> None:
    """The schema should expose the configured default value."""
    schema = _webhook_schema("webhook_123")
    assert schema({CONF_WEBHOOK_ID: "webhook_123"})[CONF_WEBHOOK_ID] == "webhook_123"


async def test_user_step_shows_form_with_generated_default() -> None:
    """The initial step should generate and retain a default webhook ID."""
    flow = AIUsageConfigFlow()
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = lambda: None
    flow._async_current_entries = lambda: []

    with patch(
        "custom_components.ai_usage.config_flow.webhook.async_generate_id",
        return_value="generated_id",
    ):
        result = await flow.async_step_user()
        second_result = await flow.async_step_user()

    assert result["type"] == "form"
    assert result["step_id"] == "user"
    assert result["errors"] == {}
    assert result["data_schema"]({CONF_WEBHOOK_ID: "generated_id"})[CONF_WEBHOOK_ID]
    assert second_result["data_schema"]({CONF_WEBHOOK_ID: "generated_id"})[
        CONF_WEBHOOK_ID
    ]
    flow.async_set_unique_id.assert_any_await("ai_usage")


async def test_user_step_rejects_invalid_and_accepts_valid_id() -> None:
    """The initial step should report invalid IDs and create valid entries."""
    flow = AIUsageConfigFlow()
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = lambda: None
    flow._async_current_entries = lambda: []

    invalid = await flow.async_step_user({CONF_WEBHOOK_ID: "bad"})
    assert invalid["errors"] == {CONF_WEBHOOK_ID: "invalid_webhook_id"}

    flow.async_create_entry = lambda **kwargs: kwargs
    valid = await flow.async_step_user({CONF_WEBHOOK_ID: " valid_id "})
    assert valid == {
        "title": "AI Usage",
        "data": {CONF_WEBHOOK_ID: "valid_id"},
    }


async def test_reconfigure_step_changes_webhook_id_directly() -> None:
    """The integration Reconfigure action opens the webhook form directly."""
    flow = AIUsageConfigFlow()
    entry = SimpleNamespace(data={CONF_WEBHOOK_ID: "old_webhook"})
    flow._get_reconfigure_entry = lambda: entry
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_mismatch = lambda: None

    form = await flow.async_step_reconfigure()
    assert form["step_id"] == "reconfigure_webhook"

    flow.async_update_and_abort = lambda current, **kwargs: {
        "entry": current,
        **kwargs,
    }
    invalid = await flow.async_step_reconfigure_webhook({CONF_WEBHOOK_ID: "bad"})
    assert invalid["errors"] == {CONF_WEBHOOK_ID: "invalid_webhook_id"}
    valid = await flow.async_step_reconfigure_webhook({CONF_WEBHOOK_ID: "new_webhook"})
    assert valid["entry"] is entry
    assert valid["data_updates"] == {CONF_WEBHOOK_ID: "new_webhook"}


async def test_add_entry_still_uses_single_entry_guard() -> None:
    """Header actions leave Add entry reserved for creating the integration."""
    flow = AIUsageConfigFlow()
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = Mock()

    result = await flow.async_step_user()

    assert result["type"] == "form"
    assert result["step_id"] == "user"
    flow._abort_if_unique_id_configured.assert_called_once_with()


def test_supported_subentry_types_register_header_actions() -> None:
    """The integration header exposes connect, remove, and webhook buttons."""
    actions = AIUsageConfigFlow.async_get_supported_subentry_types(
        SimpleNamespace(options={CONF_CODEX_ACCOUNTS: [{"account_id": "acct"}]})
    )

    assert actions == {
        SUBENTRY_CONNECT_CODEX: AIUsageActionSubentryFlow,
        SUBENTRY_REMOVE_CODEX: AIUsageActionSubentryFlow,
        SUBENTRY_WEBHOOK: AIUsageActionSubentryFlow,
    }


def test_remove_header_action_remains_registered_without_accounts() -> None:
    """Keep the removal handler registered for already rendered header buttons."""
    actions = AIUsageConfigFlow.async_get_supported_subentry_types(
        SimpleNamespace(options={})
    )

    assert SUBENTRY_CONNECT_CODEX in actions
    assert SUBENTRY_WEBHOOK in actions
    assert SUBENTRY_REMOVE_CODEX in actions


async def test_remove_codex_header_action_updates_selected_accounts() -> None:
    """The remove header button removes only the selected Codex accounts."""
    flow = AIUsageActionSubentryFlow()
    entry = SimpleNamespace(
        entry_id="entry",
        options={
            CONF_CODEX_ACCOUNTS: [
                {"account_id": "one", "label": "One"},
                {"account_id": "two", "label": "Two"},
            ]
        },
    )
    flow.handler = ("entry", SUBENTRY_REMOVE_CODEX)
    flow._get_entry = lambda: entry
    runtime = SimpleNamespace(async_remove_codex_accounts=AsyncMock())
    flow.hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_update_entry=Mock()),
        data={DOMAIN: {"entry": runtime}},
    )
    flow.async_abort = lambda **kwargs: kwargs

    form = await flow.async_step_user()
    result = await flow.async_step_user({"account_ids": ["one"]})

    assert form["step_id"] == "user"
    assert result == {"reason": "codex_accounts_removed"}
    runtime.async_remove_codex_accounts.assert_awaited_once_with({"one"})
    flow.hass.config_entries.async_update_entry.assert_called_once()
    options = flow.hass.config_entries.async_update_entry.call_args.kwargs["options"]
    assert options[CONF_CODEX_ACCOUNTS] == [{"account_id": "two", "label": "Two"}]


async def test_webhook_header_action_updates_webhook_id() -> None:
    """The webhook header button updates the parent entry configuration."""
    flow = AIUsageActionSubentryFlow()
    entry = SimpleNamespace(data={CONF_WEBHOOK_ID: "old_webhook"}, options={})
    flow.handler = ("entry", SUBENTRY_WEBHOOK)
    flow._get_entry = lambda: entry
    flow.hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_update_entry=Mock())
    )
    flow.async_abort = lambda **kwargs: kwargs

    form = await flow.async_step_user()
    result = await flow.async_step_user({CONF_WEBHOOK_ID: "new_webhook"})

    assert form["step_id"] == "user"
    assert result == {"reason": "webhook_updated"}
    flow.hass.config_entries.async_update_entry.assert_called_once_with(
        entry, data={CONF_WEBHOOK_ID: "new_webhook"}
    )


async def test_codex_header_action_saves_account_after_validation() -> None:
    """A valid callback should save the account and avoid duplicate records."""
    flow = AIUsageActionSubentryFlow()
    entry = SimpleNamespace(options={CONF_CODEX_ACCOUNTS: [{"account_id": "acct"}]})
    flow.handler = ("entry", SUBENTRY_CONNECT_CODEX)
    flow._get_entry = lambda: entry
    flow.hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_update_entry=Mock())
    )
    flow.async_abort = lambda **kwargs: kwargs
    flow._oauth = SimpleNamespace(
        redirect_uri="http://127.0.0.1:1455/auth/callback",
        async_resolve_external_data=AsyncMock(
            return_value={
                "access_token": "access",
                "refresh_token": "refresh",
                "email": "test@example.invalid",
            }
        ),
    )
    flow.async_abort = lambda **kwargs: kwargs

    with (
        patch("custom_components.ai_usage.config_flow.async_get_clientsession"),
        patch("custom_components.ai_usage.config_flow.CodexClient") as client_class,
    ):
        client_class.return_value.fetch_usage = AsyncMock(
            return_value={"account_id": "acct", "plan_type": "plus"}
        )
        result = await flow._async_finish_codex_connection("code")

    assert result == {"reason": "codex_account_connected"}
    options = flow.hass.config_entries.async_update_entry.call_args.kwargs["options"]
    accounts = options[CONF_CODEX_ACCOUNTS]
    assert len(accounts) == 1
    assert accounts[0]["account_id"] == "acct"
    assert accounts[0]["label"] == "test@example.invalid"
    assert "last_usage" not in accounts[0]


async def test_callback_url_requires_local_callback_and_matching_state() -> None:
    """Manual callback submission must validate destination and OAuth state."""
    flow = AIUsageActionSubentryFlow()
    flow.handler = ("entry", SUBENTRY_CONNECT_CODEX)
    flow._oauth = SimpleNamespace(redirect_uri="http://127.0.0.1:1455/auth/callback")
    flow._oauth_state = "expected-state"
    flow._authorize_url = "https://auth.example/authorize"
    flow.async_show_form = lambda **kwargs: kwargs
    flow._async_finish_codex_connection = AsyncMock(return_value={"step": "creation"})

    bad_path = await flow.async_step_codex_auth(
        {"callback_url": "https://example.invalid/?code=c&state=expected-state"}
    )
    bad_state = await flow.async_step_codex_auth(
        {"callback_url": "http://127.0.0.1:1455/auth/callback?code=c&state=other"}
    )
    good = await flow.async_step_codex_auth(
        {
            "callback_url": "http://127.0.0.1:1455/auth/callback?code=c&state=expected-state"
        }
    )

    assert bad_path["errors"]["callback_url"] == "invalid_codex_callback"
    assert bad_state["errors"]["callback_url"] == "invalid_codex_state"
    assert good == {"step": "creation"}
    flow._async_finish_codex_connection.assert_awaited_once_with("c")


async def test_codex_header_action_rejects_unidentified_account() -> None:
    """A usage response without a stable account identifier should abort."""
    flow = AIUsageActionSubentryFlow()
    entry = SimpleNamespace(options={})
    flow._get_entry = lambda: entry
    flow.hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_update_entry=Mock())
    )
    flow.async_abort = lambda **kwargs: kwargs
    flow._oauth = SimpleNamespace(
        redirect_uri="http://127.0.0.1:1455/auth/callback",
        async_resolve_external_data=AsyncMock(
            return_value={"access_token": "access", "refresh_token": "refresh"}
        ),
    )

    with (
        patch("custom_components.ai_usage.config_flow.async_get_clientsession"),
        patch("custom_components.ai_usage.config_flow.CodexClient") as client_class,
    ):
        client_class.return_value.fetch_usage = AsyncMock(return_value={})
        result = await flow._async_finish_codex_connection("code")

    assert result == {"reason": "codex_account_unidentified"}
    assert _usage_account_id({"user_id": "  user-123  "}) == "user-123"


async def test_codex_header_action_rejects_failed_account_validation() -> None:
    """Missing OAuth credentials should report a connection failure."""
    flow = AIUsageActionSubentryFlow()
    flow._get_entry = lambda: SimpleNamespace(options={})
    flow._oauth = SimpleNamespace(
        redirect_uri="http://127.0.0.1:1455/auth/callback",
        async_resolve_external_data=AsyncMock(return_value={}),
    )
    flow.async_abort = lambda **kwargs: kwargs

    with (
        patch("custom_components.ai_usage.config_flow.async_get_clientsession"),
        patch("custom_components.ai_usage.config_flow.CodexClient") as client_class,
    ):
        client_class.return_value.fetch_usage = AsyncMock(return_value={})
        result = await flow._async_finish_codex_connection("code")

    assert result == {"reason": "codex_connection_failed"}
