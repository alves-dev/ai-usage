"""Tests for AI Usage sensor descriptions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

from homeassistant.const import UnitOfTime

from custom_components.ai_usage.const import DOMAIN
from custom_components.ai_usage.models import AccountState, IntegrationState
from custom_components.ai_usage.sensor import (
    COMMON_ACCOUNT_SENSOR_DESCRIPTIONS,
    INTEGRATION_SENSOR_DESCRIPTIONS,
    AIUsageAccountSensor,
    AIUsageIntegrationSensor,
    _account_sensor_descriptions,
    async_setup_entry,
)

AGE_MINUTES_LOWER = 29.8
AGE_MINUTES_UPPER = 30.2
SHORT_USED_PERCENT = 12.5
SHORT_AVAILABLE_PERCENT = 87.5
EXPECTED_WINDOW_COUNT = 2
INITIAL_ENTITY_BATCH_COUNT = 2
NEW_ACCOUNT_ENTITY_BATCH_COUNT = 3


def _state(codex_payload: dict[str, Any]) -> AccountState:
    return AccountState(
        provider="codex",
        account_key="acct-test",
        account_key_quality="stable",
        account_label="Test",
        usage_data=codex_payload["usage_data"],
        status="ok",
        last_received_at=datetime.now(UTC),
    )


def test_last_sample_age_is_reported_in_minutes(
    codex_payload: dict[str, Any],
) -> None:
    """Last sample age is derived from the last received timestamp."""
    received_at = datetime.now(UTC) - timedelta(minutes=30)
    state = _state(codex_payload)
    state.last_received_at = received_at
    description = next(
        item
        for item in COMMON_ACCOUNT_SENSOR_DESCRIPTIONS
        if item.key == "last_sample_age"
    )
    assert description.native_unit_of_measurement == UnitOfTime.MINUTES
    assert AGE_MINUTES_LOWER <= description.value_fn(state) <= AGE_MINUTES_UPPER


def test_window_sensors_use_stable_window_id_and_derive_available(
    codex_payload: dict[str, Any],
) -> None:
    """Each window creates used, available and reset sensors."""
    state = _state(codex_payload)
    descriptions = _account_sensor_descriptions(state)
    available = next(
        item for item in descriptions if item.key == "window_short_available_percent"
    )
    used = next(
        item for item in descriptions if item.key == "window_short_used_percent"
    )
    reset = next(item for item in descriptions if item.key == "window_short_reset_at")
    assert used.value_fn(state) == SHORT_USED_PERCENT
    assert available.value_fn(state) == SHORT_AVAILABLE_PERCENT
    assert reset.value_fn(state) == datetime(2026, 6, 3, 22, 30, tzinfo=UTC)
    assert available.attributes_fn(state)["used_percent"] == SHORT_USED_PERCENT


def test_new_window_is_supported_without_provider_code(
    codex_payload: dict[str, Any],
) -> None:
    """A third window produces the same generic sensor set."""
    payload = dict(codex_payload["usage_data"])
    payload["windows"] = [
        *payload["windows"],
        {
            "id": "daily",
            "label": "Daily window",
            "duration_seconds": 86400,
            "used_percent": 50,
            "reset_at": "2026-06-04T00:00:00Z",
            "limit_reached": True,
        },
    ]
    state = _state(codex_payload)
    state.usage_data = payload
    keys = {description.key for description in _account_sensor_descriptions(state)}
    assert "window_daily_used_percent" in keys
    assert "window_daily_available_percent" in keys


def test_codex_account_has_usage_limit_resets_sensor() -> None:
    """The direct Codex account exposes available banked resets as a sensor."""
    state = AccountState(
        provider="codex_account",
        account_key="acct-test",
        account_key_quality="stable",
        account_label="Test",
        status="ok",
        usage_data={
            "provider_data": {
                "codex": {
                    "usage_limit_resets": {
                        "available_count": 1,
                        "available": [
                            {
                                "title": "Full reset (Weekly + 5 hr)",
                                "expires_at": "2026-12-26T05:46:00Z",
                            }
                        ],
                    }
                }
            }
        },
        last_received_at=datetime.now(UTC),
    )

    description = next(
        item
        for item in _account_sensor_descriptions(state)
        if item.key == "usage_limit_resets_available"
    )

    assert description.value_fn(state) == 1
    assert description.attributes_fn(state)["available"][0]["title"] == (
        "Full reset (Weekly + 5 hr)"
    )


def test_low_level_diagnostic_sensors_are_disabled_by_default() -> None:
    """Low-level account diagnostics do not clutter new installs."""
    disabled = {
        item.key
        for item in COMMON_ACCOUNT_SENSOR_DESCRIPTIONS
        if item.entity_registry_enabled_default is False
    }
    assert disabled == {
        "collected_at",
        "last_error",
        "last_received_at",
        "request_count",
        "source",
    }


def test_low_level_integration_sensors_are_disabled_by_default() -> None:
    """Low-level integration diagnostics are disabled by default."""
    disabled = {
        item.key
        for item in INTEGRATION_SENSOR_DESCRIPTIONS
        if item.entity_registry_enabled_default is False
    }
    assert disabled == {"last_source", "last_unscoped_error"}


def test_ingest_status_attributes_do_not_expose_webhook_id() -> None:
    """Webhook IDs must not be published as state attributes."""
    description = next(
        item
        for item in INTEGRATION_SENSOR_DESCRIPTIONS
        if item.key == "last_ingest_status"
    )
    assert "webhook_id" not in description.attributes_fn(IntegrationState())


def test_sensor_entities_read_runtime_values_and_account_picture() -> None:
    """Integration and account entities expose their current runtime values."""
    account = AccountState(
        provider="codex",
        account_key="acct-test",
        account_key_quality="stable",
        account_label="Test",
        account_data={"email": "test@example.com"},
    )
    integration_state = IntegrationState(last_ingest_status="ok")
    runtime = SimpleNamespace(
        hass=SimpleNamespace(),
        integration_state=integration_state,
        get_account_state=lambda _provider, _key: account,
        get_provider_entity_picture=lambda _provider: "/local/codex.png",
    )
    entry = SimpleNamespace(entry_id="entry-1", title="AI Usage", data={})
    integration_description = next(
        item
        for item in INTEGRATION_SENSOR_DESCRIPTIONS
        if item.key == "last_ingest_status"
    )
    integration_entity = AIUsageIntegrationSensor(
        entry, runtime, integration_description
    )
    assert integration_entity.native_value == "ok"

    account_description = next(
        item for item in _account_sensor_descriptions(account) if item.key == "account"
    )
    account_entity = AIUsageAccountSensor(entry, runtime, account, account_description)
    assert account_entity.native_value == "test@example.com"
    assert account_entity.entity_picture == "/local/codex.png"


async def test_sensor_setup_registers_new_accounts_only_once() -> None:
    """Initial and newly discovered accounts are added without duplicates."""
    account = AccountState("codex", "acct-test", "stable", "Test")
    callbacks = []
    runtime = SimpleNamespace(
        account_states=(account,),
        async_register_account_sensor_callback=lambda callback: (
            callbacks.append(callback) or (lambda: None)
        ),
    )
    entry = SimpleNamespace(
        entry_id="entry-1", title="AI Usage", data={}, async_on_unload=Mock()
    )
    hass = SimpleNamespace(data={DOMAIN: {entry.entry_id: runtime}})
    add_entities = Mock()

    await async_setup_entry(hass, entry, add_entities)
    assert add_entities.call_count == INITIAL_ENTITY_BATCH_COUNT
    callbacks[0](account)
    assert add_entities.call_count == INITIAL_ENTITY_BATCH_COUNT

    callbacks[0](AccountState("codex", "acct-new", "stable", "New"))
    assert add_entities.call_count == NEW_ACCOUNT_ENTITY_BATCH_COUNT
