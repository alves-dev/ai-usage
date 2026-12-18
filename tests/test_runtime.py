"""Tests for AI Usage runtime state and webhook handling."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from custom_components.ai_usage.codex_auth import CodexAuth
from custom_components.ai_usage.codex_client import CodexApiError
from custom_components.ai_usage.const import (
    DOMAIN,
    INGEST_STATUS_INVALID_JSON,
    PROVIDER_CODEX_ACCOUNT,
)
from custom_components.ai_usage.models import (
    AccountIdentity,
    AccountState,
    IngestContext,
)
from custom_components.ai_usage.runtime import AIUsageRuntime, _metadata_compare
from custom_components.ai_usage.validation import validate_payload


class FakeBus:
    """Capture Home Assistant events."""

    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    def async_fire(self, event: str, data: dict) -> None:
        self.events.append((event, data))


EXPECTED_APPLY_DISPATCHES = 3
TWO_POLLS = 2
TWO_DIRECT_ACCOUNTS = 2
ONE_MINUTE = 60
NEW_ACCOUNT_DISPATCHES_FOR_TWO_POLLS = 5


def _hass() -> SimpleNamespace:
    return SimpleNamespace(data={}, bus=FakeBus())


def _entry() -> SimpleNamespace:
    return SimpleNamespace(entry_id="entry-1", title="AI Usage")


def _runtime_instance(hass: SimpleNamespace) -> AIUsageRuntime:
    with patch("custom_components.ai_usage.runtime.AIUsageStorage") as storage_class:
        runtime = AIUsageRuntime(hass, _entry())
    runtime._storage = storage_class.return_value
    return runtime


def test_runtime_account_callbacks_and_metadata() -> None:
    """Runtime should register callbacks and compare only persisted metadata."""
    account = SimpleNamespace(
        persisted_metadata=lambda: {
            "provider": "codex",
            "request_count": 4,
            "last_seen_at": "now",
            "account_label": "Test",
        }
    )
    assert _metadata_compare(None) is None
    assert _metadata_compare(account) == {"provider": "codex", "account_label": "Test"}


def test_runtime_callback_removers_are_idempotent() -> None:
    """Repeated unload callbacks must not raise when HA unloads twice."""
    runtime = _runtime_instance(_hass())
    sensor_remove = runtime.async_register_account_sensor_callback(
        lambda _account: None
    )
    binary_remove = runtime.async_register_account_binary_sensor_callback(
        lambda _account: None
    )

    sensor_remove()
    sensor_remove()
    binary_remove()
    binary_remove()

    assert runtime._account_sensor_callbacks == []
    assert runtime._account_binary_sensor_callbacks == []


async def test_runtime_setup_loads_accounts_and_registers_images() -> None:
    """Runtime setup should load persisted accounts before platform setup."""
    hass = _hass()
    entry = _entry()
    with patch("custom_components.ai_usage.runtime.AIUsageStorage") as storage_class:
        account = SimpleNamespace(provider="codex", account_key="acct-1")
        storage_class.return_value.async_load_accounts = AsyncMock(
            return_value=[account]
        )
        with (
            patch(
                "custom_components.ai_usage.runtime.async_register_provider_static_paths",
                new=AsyncMock(),
            ) as register_paths,
            patch("custom_components.ai_usage.runtime.er.async_get"),
            patch(
                "custom_components.ai_usage.runtime.er.async_entries_for_config_entry",
                return_value=[],
            ),
            patch("custom_components.ai_usage.runtime.dr.async_get"),
            patch(
                "custom_components.ai_usage.runtime.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            runtime = AIUsageRuntime(hass, entry)
            await runtime.async_setup()

    register_paths.assert_awaited_once_with(hass)
    assert runtime.account_states == (account,)
    assert runtime.integration_state.known_accounts == 1
    assert runtime.integration_state.known_accounts_by_provider == {"codex": 1}


async def test_runtime_setup_prunes_disconnected_codex_account_records() -> None:
    """Previously disconnected Codex accounts are cleaned on integration startup."""
    hass = _hass()
    entry = _entry()
    entry.options = {"codex_accounts": []}
    account = AccountState(
        provider=PROVIDER_CODEX_ACCOUNT,
        account_key="acct-orphaned",
        account_key_quality="stable",
        account_label="Old Codex account",
    )
    with patch("custom_components.ai_usage.runtime.AIUsageStorage") as storage_class:
        storage_class.return_value.async_load_accounts = AsyncMock(
            return_value=[account]
        )
        with (
            patch(
                "custom_components.ai_usage.runtime.async_register_provider_static_paths",
                new=AsyncMock(),
            ),
            patch("custom_components.ai_usage.runtime.er.async_get"),
            patch(
                "custom_components.ai_usage.runtime.er.async_entries_for_config_entry",
                return_value=[],
            ),
            patch("custom_components.ai_usage.runtime.dr.async_get"),
            patch(
                "custom_components.ai_usage.runtime.dr.async_entries_for_config_entry",
                return_value=[],
            ),
        ):
            runtime = AIUsageRuntime(hass, entry)
            runtime.async_remove_codex_accounts = AsyncMock()
            await runtime.async_setup()

    runtime.async_remove_codex_accounts.assert_awaited_once_with({"acct-orphaned"})


async def test_runtime_schedules_one_periodic_codex_poll_for_current_accounts() -> None:
    """Periodic polling refreshes current options and is removed on unload."""
    hass = _hass()
    pending: list[object] = []
    hass.async_create_task = pending.append
    entry = _entry()
    first_record = {"account_id": "acct-one", "token": {}}
    second_record = {"account_id": "acct-two", "token": {}}
    entry.options = {
        "codex_accounts": [first_record, second_record],
        "collection_interval": 90,
    }
    runtime = _runtime_instance(hass)
    runtime.entry = entry
    runtime.async_refresh_codex_account = AsyncMock()
    unsubscribe = Mock()

    with patch(
        "custom_components.ai_usage.runtime.async_track_time_interval",
        return_value=unsubscribe,
    ) as track_interval:
        runtime._setup_codex_accounts()

        assert track_interval.call_args.args[2] == timedelta(seconds=90)
        assert len(pending) == TWO_DIRECT_ACCOUNTS
        for task in pending:
            await task
        runtime.async_refresh_codex_account.reset_mock()

        callback = track_interval.call_args.args[1]
        entry.options["codex_accounts"] = [second_record]
        await callback(datetime.now(UTC))

    runtime.async_refresh_codex_account.assert_awaited_once_with(second_record)
    await runtime.async_unload()
    unsubscribe.assert_called_once_with()


def test_runtime_codex_collection_interval_defaults_to_one_minute() -> None:
    """Missing or invalid intervals use the supported one-minute minimum."""
    assert AIUsageRuntime._codex_collection_interval({}) == ONE_MINUTE
    assert (
        AIUsageRuntime._codex_collection_interval({"collection_interval": "bad"})
        == ONE_MINUTE
    )
    assert AIUsageRuntime._codex_collection_interval({"collection_interval": 300}) == (
        ONE_MINUTE
    )


async def test_runtime_removes_codex_account_data_and_registry_entries() -> None:
    """Removing a direct Codex account also clears persisted state and HA records."""
    hass = _hass()
    runtime = _runtime_instance(hass)
    runtime._storage.async_save_accounts = AsyncMock()
    account = AccountState(
        provider=PROVIDER_CODEX_ACCOUNT,
        account_key="acct-remove",
        account_key_quality="stable",
        account_label="Connected Codex",
    )
    runtime.accounts[(PROVIDER_CODEX_ACCOUNT, "acct-remove")] = account

    sensor_prefix = f"{runtime.entry.entry_id}:codex_account:acct-remove:"
    entities = [
        SimpleNamespace(
            unique_id=f"{sensor_prefix}usage_limit_resets_available",
            entity_id="sensor.codex_resets",
        ),
        SimpleNamespace(
            unique_id=f"{runtime.entry.entry_id}:last_source",
            entity_id="sensor.last_source",
        ),
    ]
    entity_registry = SimpleNamespace(async_remove=Mock())
    entity_device = SimpleNamespace(
        id="device-codex",
        identifiers={(DOMAIN, f"{runtime.entry.entry_id}:codex_account:acct-remove")},
    )
    parent_device = SimpleNamespace(
        id="device-parent", identifiers={(DOMAIN, runtime.entry.entry_id)}
    )
    device_registry = SimpleNamespace(async_remove_device=Mock())

    with (
        patch(
            "custom_components.ai_usage.runtime.er.async_get",
            return_value=entity_registry,
        ),
        patch(
            "custom_components.ai_usage.runtime.er.async_entries_for_config_entry",
            return_value=entities,
        ),
        patch(
            "custom_components.ai_usage.runtime.dr.async_get",
            return_value=device_registry,
        ),
        patch(
            "custom_components.ai_usage.runtime.dr.async_entries_for_config_entry",
            return_value=[entity_device, parent_device],
        ),
        patch("custom_components.ai_usage.runtime.async_dispatcher_send"),
    ):
        await runtime.async_remove_codex_accounts({"acct-remove"})

    assert runtime.account_states == ()
    entity_registry.async_remove.assert_called_once_with("sensor.codex_resets")
    device_registry.async_remove_device.assert_called_once_with("device-codex")
    runtime._storage.async_save_accounts.assert_awaited_once_with(())


def test_runtime_finds_codex_accounts_from_registry_only() -> None:
    """Stale account IDs can be recovered after their storage record is gone."""
    runtime = _runtime_instance(_hass())
    entity = SimpleNamespace(unique_id="entry-1:codex_account:acct-registry:sensor_key")
    device = SimpleNamespace(
        identifiers={(DOMAIN, "entry-1:codex_account:acct-registry")}
    )

    with (
        patch("custom_components.ai_usage.runtime.er.async_get"),
        patch(
            "custom_components.ai_usage.runtime.er.async_entries_for_config_entry",
            return_value=[entity],
        ),
        patch("custom_components.ai_usage.runtime.dr.async_get"),
        patch(
            "custom_components.ai_usage.runtime.dr.async_entries_for_config_entry",
            return_value=[device],
        ),
    ):
        assert runtime._registered_codex_account_ids() == {"acct-registry"}


def test_unknown_provider_has_configuration_url() -> None:
    """Unknown provider metadata points users to the integration repository."""
    runtime = _runtime_instance(_hass())
    metadata = runtime.get_provider_metadata("unknown")
    assert metadata.configuration_url == "https://github.com/alves-dev/ai-usage"


async def test_runtime_apply_sample_notifies_and_saves(codex_payload: dict) -> None:
    """A new account should be saved and notify both platform callback types."""
    hass = _hass()
    runtime = _runtime_instance(hass)
    runtime._storage.async_save_accounts = AsyncMock()
    sensor_accounts: list[object] = []
    binary_accounts: list[object] = []
    runtime.async_register_account_sensor_callback(sensor_accounts.append)
    runtime.async_register_account_binary_sensor_callback(binary_accounts.append)
    envelope = validate_payload(codex_payload)
    identity = AccountIdentity(
        provider="codex",
        account_key="acct-test",
        account_key_quality="stable",
        id_kind="account_id",
        id_value="acct-test",
        label="Test",
    )
    context = IngestContext("test", datetime(2026, 6, 3, tzinfo=UTC))

    with patch("custom_components.ai_usage.runtime.async_dispatcher_send") as send:
        created = await runtime.async_apply_account_sample(envelope, identity, context)

    assert created is True
    assert len(sensor_accounts) == 1
    assert len(binary_accounts) == 1
    assert runtime.get_account_state("codex", "acct-test").request_count == 1
    runtime._storage.async_save_accounts.assert_awaited_once()
    assert send.call_count == EXPECTED_APPLY_DISPATCHES


async def test_runtime_records_results_and_unscoped_errors(error_payload: dict) -> None:
    """Runtime should update integration diagnostics for errors."""
    hass = _hass()
    runtime = _runtime_instance(hass)
    envelope = validate_payload(error_payload)
    received_at = datetime(2026, 6, 3, tzinfo=UTC)
    context = IngestContext("webhook", received_at, "webhook-1", "127.0.0.1")

    await runtime.async_record_unscoped_error(
        envelope,
        context,
        error_code="not_authenticated",
        message="Not authenticated",
    )
    assert runtime.integration_state.last_unscoped_error == "not_authenticated"
    assert runtime.integration_state.last_unscoped_error_provider == "codex"

    result = SimpleNamespace(
        ingest_status="account_unidentified",
        message="Not authenticated",
        provider="codex",
        account_key=None,
        provider_status="not_authenticated",
        created_account=False,
    )
    with patch("custom_components.ai_usage.runtime.async_dispatcher_send") as send:
        await runtime.async_record_ingest_result(result, context, envelope)

    state = runtime.integration_state
    assert state.last_webhook_received_at == received_at
    assert state.last_source == envelope.source
    assert state.last_provider == "codex"
    assert hass.bus.events[0][1]["ingest_status"] == "account_unidentified"
    send.assert_called_once()


async def test_runtime_webhook_returns_bad_request_without_logging_webhook_id(
    caplog,
) -> None:
    """Invalid JSON should return the documented webhook response."""
    hass = _hass()
    runtime = _runtime_instance(hass)
    request = SimpleNamespace(
        remote="127.0.0.1",
        json=AsyncMock(side_effect=ValueError()),
    )

    with patch("custom_components.ai_usage.runtime.async_dispatcher_send"):
        response = await runtime.async_handle_webhook(
            hass,
            "webhook-1",
            request,  # type: ignore[arg-type]
        )

    assert response.status == HTTPStatus.BAD_REQUEST
    assert response.text is not None
    assert INGEST_STATUS_INVALID_JSON in response.text
    assert "webhook-1" not in caplog.text
    assert INGEST_STATUS_INVALID_JSON in caplog.text


async def test_runtime_webhook_delegates_valid_payload(
    codex_payload: dict,
) -> None:
    """Valid webhook requests should delegate to the ingestion service."""
    hass = _hass()
    runtime = _runtime_instance(hass)
    runtime.ingestion_service.async_ingest_payload = AsyncMock(
        return_value=SimpleNamespace(
            as_response=lambda: {"ok": True},
            http_status=HTTPStatus.OK,
        )
    )
    request = SimpleNamespace(
        remote="127.0.0.1",
        json=AsyncMock(return_value=codex_payload),
    )

    response = await runtime.async_handle_webhook(
        hass,
        "webhook-1",
        request,  # type: ignore[arg-type]
    )

    assert response.status == HTTPStatus.OK
    runtime.ingestion_service.async_ingest_payload.assert_awaited_once()


async def test_runtime_unload_clears_callbacks() -> None:
    """Unloading should release platform callback references."""
    runtime = _runtime_instance(_hass())
    runtime._account_sensor_callbacks.append(lambda _account: None)
    runtime._account_binary_sensor_callbacks.append(lambda _account: None)
    await runtime.async_unload()
    assert runtime._account_sensor_callbacks == []
    assert runtime._account_binary_sensor_callbacks == []


async def test_direct_codex_usage_creates_and_updates_account() -> None:
    """A direct account should persist usage and update the same device on polling."""
    hass = _hass()
    runtime = _runtime_instance(hass)
    runtime._storage.async_save_accounts = AsyncMock()
    record = {"account_id": "acct-direct", "label": "Direct account"}
    usage = {"plan_type": "plus", "rate_limit": {}}
    new_accounts: list[object] = []
    runtime.async_register_account_sensor_callback(new_accounts.append)

    with patch("custom_components.ai_usage.runtime.async_dispatcher_send") as send:
        await runtime._apply_codex_usage(record, usage)
        await runtime._apply_codex_usage(record, usage)

    account = runtime.get_account_state("codex_account", "acct-direct")
    assert account.status == "ok"
    assert account.plan_data == {"type": "plus"}
    assert account.request_count == TWO_POLLS
    assert runtime.integration_state.known_accounts == 1
    assert len(new_accounts) == 1
    assert runtime._storage.async_save_accounts.await_count == TWO_POLLS
    assert send.call_count == NEW_ACCOUNT_DISPATCHES_FOR_TWO_POLLS


async def test_direct_codex_error_creates_diagnostic_account() -> None:
    """A failed poll should surface a problem even before any usage succeeds."""
    hass = _hass()
    pending = []
    hass.async_create_task = pending.append
    runtime = _runtime_instance(hass)
    runtime._storage.async_save_accounts = AsyncMock()

    with patch("custom_components.ai_usage.runtime.async_dispatcher_send"):
        runtime._apply_codex_error({"account_id": "acct-direct"}, "unavailable")
        assert len(pending) == 1
        await pending.pop()

    account = runtime.get_account_state("codex_account", "acct-direct")
    assert account.status == "provider_unavailable"
    assert account.error.code == "collection_error"
    assert account.error.message == "unavailable"
    runtime._storage.async_save_accounts.assert_awaited_once()


async def test_direct_codex_unauthorized_poll_refreshes_and_saves_token() -> None:
    """An expired access token should refresh once and persist rotated tokens."""
    hass = _hass()
    hass.config_entries = SimpleNamespace(async_update_entry=Mock())
    entry = _entry()
    record = {
        "account_id": "acct-direct",
        "token": {"access_token": "old", "refresh_token": "refresh"},
    }
    entry.options = {"codex_accounts": [record]}
    runtime = _runtime_instance(hass)
    runtime.entry = entry
    runtime._storage.async_save_accounts = AsyncMock()
    client = SimpleNamespace(
        fetch_usage=AsyncMock(
            side_effect=[
                CodexApiError("expired", status=HTTPStatus.UNAUTHORIZED),
                {"plan_type": "plus", "rate_limit": {}},
            ]
        ),
        fetch_rate_limit_reset_credits=AsyncMock(
            return_value={"available_count": 0, "credits": []}
        ),
        refresh=AsyncMock(return_value=CodexAuth("new", "new-refresh", "acct-direct")),
    )

    with (
        patch("custom_components.ai_usage.runtime.CodexClient", return_value=client),
        patch("custom_components.ai_usage.runtime.async_get_clientsession"),
        patch("custom_components.ai_usage.runtime.async_dispatcher_send"),
    ):
        await runtime.async_refresh_codex_account(record)

    assert client.fetch_usage.await_count == TWO_POLLS
    client.refresh.assert_awaited_once()
    options = hass.config_entries.async_update_entry.call_args.kwargs["options"]
    assert options["codex_accounts"][0]["token"]["access_token"] == "new"
    assert runtime.get_account_state("codex_account", "acct-direct").status == "ok"


async def test_direct_codex_failed_poll_records_error() -> None:
    """A service error should be visible on the account device."""
    hass = _hass()
    pending = []
    hass.async_create_task = pending.append
    runtime = _runtime_instance(hass)
    runtime._storage.async_save_accounts = AsyncMock()
    client = SimpleNamespace(
        fetch_usage=AsyncMock(side_effect=CodexApiError("unavailable", status=503))
    )
    record = {
        "account_id": "acct-direct",
        "token": {"access_token": "access", "refresh_token": "refresh"},
    }

    with (
        patch("custom_components.ai_usage.runtime.CodexClient", return_value=client),
        patch("custom_components.ai_usage.runtime.async_get_clientsession"),
        patch("custom_components.ai_usage.runtime.async_dispatcher_send"),
    ):
        await runtime.async_refresh_codex_account(record)
        await pending.pop()

    account = runtime.get_account_state("codex_account", "acct-direct")
    assert account.status == "provider_unavailable"
    assert account.error.message == "unavailable"
