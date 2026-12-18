"""Runtime state and webhook transport for AI Usage."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
import logging
from typing import Any

from aiohttp.web import Request, Response, json_response
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval

from .codex_auth import CodexAuth
from .codex_client import CodexApiError, CodexClient
from .codex_usage import normalize_codex_usage
from .const import (
    DOMAIN,
    EVENT_WEBHOOK_RECEIVED,
    INGEST_STATUS_INVALID_JSON,
    INGEST_STATUS_OK,
    PROVIDER_CODEX_ACCOUNT,
    UNKNOWN_PROVIDER_CONFIGURATION_URL,
    account_update_signal,
    accounts_changed_signal,
    integration_update_signal,
    provider_update_signal,
)
from .images import async_register_provider_static_paths, provider_entity_picture
from .ingestion import AIUsageIngestionService
from .models import (
    AccountIdentity,
    AccountState,
    IngestContext,
    IngestResult,
    IntegrationState,
    PayloadEnvelope,
    ProviderError,
    ProviderMetadata,
)
from .providers import PROVIDER_HANDLERS
from .storage import AIUsageStorage

_LOGGER = logging.getLogger(__name__)
_LEGACY_CODEX_COLLECTION_INTERVAL = 300

AccountCallback = Callable[[AccountState], None]


class AIUsageRuntime:
    """Hold runtime state and process webhook requests."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the runtime."""
        self.hass = hass
        self.entry = entry
        self.integration_state = IntegrationState()
        self.accounts: dict[tuple[str, str], AccountState] = {}
        self.ingestion_service = AIUsageIngestionService(self)
        self._storage = AIUsageStorage(hass, entry.entry_id)
        self._account_sensor_callbacks: list[AccountCallback] = []
        self._account_binary_sensor_callbacks: list[AccountCallback] = []
        self._codex_unsubscribers: list[Callable[[], None]] = []

    async def async_setup(self) -> None:
        """Load runtime state required before platforms are set up."""
        await async_register_provider_static_paths(self.hass)

        for account in await self._storage.async_load_accounts():
            key = (account.provider, account.account_key)
            self.accounts[key] = account

        connected_account_ids = self._connected_codex_account_ids()
        orphaned_account_ids = self._orphaned_codex_account_ids(connected_account_ids)
        if orphaned_account_ids:
            await self.async_remove_codex_accounts(orphaned_account_ids)

        self._update_known_account_counts()
        self._setup_codex_accounts()

    def _connected_codex_account_ids(self) -> set[str]:
        """Return Codex account IDs configured on the entry."""
        return {
            str(record["account_id"])
            for record in getattr(self.entry, "options", {}).get("codex_accounts", [])
            if isinstance(record, dict) and record.get("account_id")
        }

    def _orphaned_codex_account_ids(self, connected_account_ids: set[str]) -> set[str]:
        """Find saved or registered Codex accounts without a connection."""
        orphaned_ids = {
            account.account_key
            for account in self.account_states
            if account.provider == PROVIDER_CODEX_ACCOUNT
            and account.account_key not in connected_account_ids
        }
        orphaned_ids.update(
            self._registered_codex_account_ids() - connected_account_ids
        )
        return orphaned_ids

    async def async_unload(self) -> None:
        """Release runtime callbacks."""
        for unsubscribe in self._codex_unsubscribers:
            unsubscribe()
        self._codex_unsubscribers.clear()
        self._account_sensor_callbacks.clear()
        self._account_binary_sensor_callbacks.clear()

    def _registered_codex_account_ids(self) -> set[str]:
        """Find Codex account IDs left in entity or device registries."""
        identifier_prefix = self._codex_account_identifier_prefix()
        return self._registered_codex_entity_account_ids(
            identifier_prefix
        ) | self._registered_codex_device_account_ids(identifier_prefix)

    def _registered_codex_entity_account_ids(self, identifier_prefix: str) -> set[str]:
        """Return Codex account IDs represented by registered entities."""
        account_ids: set[str] = set()
        entity_registry = er.async_get(self.hass)
        for entity in er.async_entries_for_config_entry(
            entity_registry, self.entry.entry_id
        ):
            if not entity.unique_id.startswith(identifier_prefix):
                continue
            account_id = entity.unique_id[len(identifier_prefix) :].partition(":")[0]
            if account_id:
                account_ids.add(account_id)
        return account_ids

    def _registered_codex_device_account_ids(self, identifier_prefix: str) -> set[str]:
        """Return Codex account IDs represented by registered devices."""
        account_ids: set[str] = set()
        device_registry = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(
            device_registry, self.entry.entry_id
        ):
            for domain, identifier in device.identifiers:
                if domain != DOMAIN or not identifier.startswith(identifier_prefix):
                    continue
                account_id = identifier[len(identifier_prefix) :]
                if account_id:
                    account_ids.add(account_id)
        return account_ids

    def _codex_account_identifier_prefix(self) -> str:
        return f"{self.entry.entry_id}:{PROVIDER_CODEX_ACCOUNT}:"

    async def async_remove_codex_accounts(self, account_ids: set[str]) -> None:
        """Remove Codex account state, stored metadata, entities, and devices."""
        if not account_ids:
            return

        for account_id in account_ids:
            self.accounts.pop((PROVIDER_CODEX_ACCOUNT, account_id), None)

        entity_registry = er.async_get(self.hass)
        unique_id_prefixes = {
            f"{self.entry.entry_id}:{PROVIDER_CODEX_ACCOUNT}:{account_id}:"
            for account_id in account_ids
        }
        for entity in er.async_entries_for_config_entry(
            entity_registry, self.entry.entry_id
        ):
            if any(
                entity.unique_id.startswith(prefix) for prefix in unique_id_prefixes
            ):
                entity_registry.async_remove(entity.entity_id)

        device_registry = dr.async_get(self.hass)
        account_identifiers = {
            (
                DOMAIN,
                f"{self.entry.entry_id}:{PROVIDER_CODEX_ACCOUNT}:{account_id}",
            )
            for account_id in account_ids
        }
        for device in dr.async_entries_for_config_entry(
            device_registry, self.entry.entry_id
        ):
            if device.identifiers & account_identifiers:
                device_registry.async_remove_device(device.id)

        self._update_known_account_counts()
        await self._storage.async_save_accounts(self.account_states)
        async_dispatcher_send(
            self.hass,
            accounts_changed_signal(self.entry.entry_id),
        )
        async_dispatcher_send(
            self.hass,
            integration_update_signal(self.entry.entry_id),
        )

    @property
    def account_states(self) -> tuple[AccountState, ...]:
        """Return known account states."""
        return tuple(
            self.accounts[key]
            for key in sorted(self.accounts, key=lambda item: (item[0], item[1]))
        )

    def get_account_state(self, provider: str, account_key: str) -> AccountState:
        """Return state for a provider account."""
        return self.accounts[(provider, account_key)]

    def get_provider_metadata(self, provider: str) -> ProviderMetadata:
        """Return display metadata for a provider."""
        handler = PROVIDER_HANDLERS.get(provider)
        if handler is not None:
            return handler.metadata
        return ProviderMetadata(
            provider=provider,
            provider_name="Unknown provider",
            manufacturer="AI provider",
            model="AI usage account",
            configuration_url=UNKNOWN_PROVIDER_CONFIGURATION_URL,
        )

    def get_provider_entity_picture(self, provider: str) -> str | None:
        """Return the local provider image URL if the file is registered."""
        return provider_entity_picture(self.hass, provider)

    def async_register_account_sensor_callback(
        self,
        callback: AccountCallback,
    ) -> Callable[[], None]:
        """Register a callback used by the sensor platform for new accounts."""
        self._account_sensor_callbacks.append(callback)

        def _remove() -> None:
            if callback in self._account_sensor_callbacks:
                self._account_sensor_callbacks.remove(callback)

        return _remove

    def async_register_account_binary_sensor_callback(
        self,
        callback: AccountCallback,
    ) -> Callable[[], None]:
        """Register a callback used by the binary sensor platform for accounts."""
        self._account_binary_sensor_callbacks.append(callback)

        def _remove() -> None:
            if callback in self._account_binary_sensor_callbacks:
                self._account_binary_sensor_callbacks.remove(callback)

        return _remove

    async def async_apply_account_sample(
        self,
        envelope: PayloadEnvelope,
        identity: AccountIdentity,
        context: IngestContext,
    ) -> bool:
        """Create or update the account state represented by a payload."""
        key = (identity.provider, identity.account_key)
        account = self.accounts.get(key)
        created_account = account is None
        before_metadata = _metadata_compare(account) if account is not None else None

        if account is None:
            account = AccountState(
                provider=identity.provider,
                account_key=identity.account_key,
                account_key_quality=identity.account_key_quality,
                account_label=identity.label,
            )
            self.accounts[key] = account

        account.apply(envelope, identity, context.received_at)
        self._update_known_account_counts()

        after_metadata = _metadata_compare(account)
        if created_account or before_metadata != after_metadata:
            await self._storage.async_save_accounts(self.account_states)

        if created_account:
            self._notify_new_account(account)
            async_dispatcher_send(
                self.hass,
                accounts_changed_signal(self.entry.entry_id),
            )

        async_dispatcher_send(
            self.hass,
            account_update_signal(
                self.entry.entry_id,
                identity.provider,
                identity.account_key,
            ),
        )
        async_dispatcher_send(
            self.hass,
            provider_update_signal(self.entry.entry_id, identity.provider),
        )
        return created_account

    async def async_record_unscoped_error(
        self,
        envelope: PayloadEnvelope,
        context: IngestContext,
        *,
        error_code: str,
        message: str,
    ) -> None:
        """Record a valid provider payload that cannot be tied to an account."""
        state = self.integration_state
        state.last_unscoped_error = error_code
        state.last_unscoped_error_message = message
        state.last_unscoped_error_provider = envelope.provider
        state.last_unscoped_error_received_at = context.received_at
        state.last_unscoped_error_source = envelope.source
        state.last_unscoped_error_source_version = envelope.source_version
        state.last_unscoped_error_collected_at = envelope.collected_at

    async def async_record_ingest_result(
        self,
        result: IngestResult,
        context: IngestContext,
        envelope: PayloadEnvelope | None = None,
    ) -> None:
        """Update parent device state after an ingestion attempt."""
        state = self.integration_state
        state.last_ingest_status = result.ingest_status
        state.last_ingest_error_message = (
            result.message if result.ingest_status != INGEST_STATUS_OK else None
        )
        if context.transport == "webhook":
            state.last_webhook_received_at = context.received_at

        if envelope is not None:
            state.last_source = envelope.source
            state.last_source_version = envelope.source_version
            state.last_schema_version = envelope.schema_version
            state.last_provider = envelope.provider
        elif result.provider is not None:
            state.last_provider = result.provider

        state.last_account_key = result.account_key
        self._update_known_account_counts()

        async_dispatcher_send(self.hass, integration_update_signal(self.entry.entry_id))
        if context.transport == "webhook":
            self.hass.bus.async_fire(
                EVENT_WEBHOOK_RECEIVED,
                {
                    "entry_id": self.entry.entry_id,
                    "provider": result.provider,
                    "account_key": result.account_key,
                    "ingest_status": result.ingest_status,
                    "provider_status": result.provider_status,
                    "created_account": result.created_account,
                    "known_accounts": state.known_accounts,
                },
            )

    async def async_handle_webhook(
        self,
        _hass: HomeAssistant,
        webhook_id: str,
        request: Request,
    ) -> Response:
        """Handle an incoming webhook payload."""
        received_at = datetime.now(UTC)
        request_remote = request.remote

        try:
            payload: Any = await request.json()
        except Exception as err:
            _LOGGER.warning(
                "Invalid AI Usage webhook JSON (status=%s): %s",
                INGEST_STATUS_INVALID_JSON,
                err,
            )
            result = IngestResult(
                ok=False,
                http_status=HTTPStatus.BAD_REQUEST,
                ingest_status=INGEST_STATUS_INVALID_JSON,
                message="invalid_json",
            )
            await self.async_record_ingest_result(
                result,
                IngestContext(
                    transport="webhook",
                    received_at=received_at,
                    webhook_id=webhook_id,
                    request_remote=request_remote,
                ),
            )
            return json_response(result.as_response(), status=result.http_status)

        result = await self.ingestion_service.async_ingest_payload(
            payload,
            received_at=received_at,
            transport="webhook",
            context={
                "webhook_id": webhook_id,
                "request_remote": request_remote,
            },
        )
        return json_response(result.as_response(), status=result.http_status)

    def _notify_new_account(self, account: AccountState) -> None:
        """Ask registered platforms to add entities for a new account."""
        for callback in tuple(self._account_sensor_callbacks):
            callback(account)
        for callback in tuple(self._account_binary_sensor_callbacks):
            callback(account)

    def _update_known_account_counts(self) -> None:
        """Update account count fields on the parent integration state."""
        counts: dict[str, int] = {}
        for provider, _account_key in self.accounts:
            counts[provider] = counts.get(provider, 0) + 1
        self.integration_state.known_accounts = len(self.accounts)
        self.integration_state.known_accounts_by_provider = counts

    def _setup_codex_accounts(self) -> None:
        """Schedule polling for internally connected Codex accounts."""
        options = getattr(self.entry, "options", {})
        records = self._configured_codex_accounts(options)
        if not records:
            return

        for record in records:
            self.hass.async_create_task(self.async_refresh_codex_account(record))

        interval = self._codex_collection_interval(options)
        unsubscribe = async_track_time_interval(
            self.hass,
            self._async_poll_codex_accounts,
            timedelta(seconds=interval),
        )
        self._codex_unsubscribers.append(unsubscribe)
        _LOGGER.debug(
            "Scheduled Codex account polling every %s seconds", interval
        )

    async def _async_poll_codex_accounts(self, _now: datetime) -> None:
        """Refresh all currently configured Codex accounts."""
        options = getattr(self.entry, "options", {})
        for record in self._configured_codex_accounts(options):
            await self.async_refresh_codex_account(record)

    @staticmethod
    def _configured_codex_accounts(options: dict[str, Any]) -> list[dict[str, Any]]:
        """Return valid direct Codex account records from entry options."""
        return [
            record
            for record in options.get("codex_accounts", [])
            if isinstance(record, dict) and record.get("account_id")
        ]

    @staticmethod
    def _codex_collection_interval(options: dict[str, Any]) -> int:
        """Return the configured polling interval with a safe minimum."""
        try:
            interval = int(options.get("collection_interval", 60))
        except (TypeError, ValueError):
            interval = 60
        if interval == _LEGACY_CODEX_COLLECTION_INTERVAL:
            interval = 60
        return max(60, interval)

    async def async_refresh_codex_account(self, record: dict[str, Any]) -> None:
        """Fetch and apply one internally connected Codex account."""
        account_id = str(record.get("account_id", "")).strip()
        token = record.get("token")
        if not account_id or not isinstance(token, dict):
            return

        auth = CodexAuth(
            access_token=str(token.get("access_token", "")),
            refresh_token=str(token.get("refresh_token", "")),
            account_id=account_id,
        )
        client = CodexClient(async_get_clientsession(self.hass))
        try:
            try:
                usage = await client.fetch_usage(auth)
            except CodexApiError as err:
                if err.status != HTTPStatus.UNAUTHORIZED:
                    raise
                auth = await client.refresh(auth)
                self._update_codex_record_token(account_id, auth)
                usage = await client.fetch_usage(auth)

            reset_credits = None
            try:
                reset_credits = await client.fetch_rate_limit_reset_credits(auth)
            except CodexApiError as err:
                if err.status == HTTPStatus.UNAUTHORIZED:
                    auth = await client.refresh(auth)
                    self._update_codex_record_token(account_id, auth)
                    usage = await client.fetch_usage(auth)
                    reset_credits = await client.fetch_rate_limit_reset_credits(auth)
                else:
                    _LOGGER.debug(
                        "Codex reset credits unavailable for %s: %s", account_id, err
                    )
            await self._apply_codex_usage(record, usage, reset_credits)
        except Exception as err:
            _LOGGER.warning("Codex usage collection failed for %s: %s", account_id, err)
            self._apply_codex_error(record, str(err))

    async def _apply_codex_usage(
        self,
        record: dict[str, Any],
        payload: dict[str, Any],
        reset_credits: dict[str, Any] | None = None,
    ) -> None:
        """Apply normalized Codex usage to a dedicated account device."""
        now = datetime.now(UTC)
        account_id = str(record["account_id"])
        key = (PROVIDER_CODEX_ACCOUNT, account_id)
        account = self.accounts.get(key)
        created = account is None
        if account is None:
            account = AccountState(
                provider=PROVIDER_CODEX_ACCOUNT,
                account_key=account_id,
                account_key_quality="stable",
                account_label=str(record.get("label") or account_id),
            )
            self.accounts[key] = account

        normalized = normalize_codex_usage(payload, reset_credits)
        account.account_data = {
            "id": account_id,
            "id_kind": "provider_account_id",
            "label": account.account_label,
            "email": record.get("email"),
        }
        account.plan_data = normalized["plan"]
        account.usage_data = normalized
        account.status = "ok"
        account.error = None
        account.source = "codex_account_connection"
        account.source_version = "1"
        account.schema_version = "codex_wham_usage"
        account.collected_at = now
        account.last_received_at = now
        account.request_count += 1
        await self._persist_and_notify_codex_account(account, created)

    def _apply_codex_error(self, record: dict[str, Any], message: str) -> None:
        """Record a collection error on the dedicated Codex account device."""
        account_id = str(record.get("account_id", ""))
        if not account_id:
            return
        key = (PROVIDER_CODEX_ACCOUNT, account_id)
        account = self.accounts.get(key)
        created = account is None
        if account is None:
            account = AccountState(
                provider=PROVIDER_CODEX_ACCOUNT,
                account_key=account_id,
                account_key_quality="stable",
                account_label=str(record.get("label") or account_id),
            )
            self.accounts[key] = account
        account.status = "provider_unavailable"
        account.error = ProviderError("collection_error", message)
        account.source = "codex_account_connection"
        account.source_version = "1"
        account.last_received_at = datetime.now(UTC)
        account.request_count += 1
        self.hass.async_create_task(
            self._persist_and_notify_codex_account(account, created)
        )

    async def _persist_and_notify_codex_account(
        self,
        account: AccountState,
        created: bool,
    ) -> None:
        """Persist and notify entities for a direct Codex account."""
        self._update_known_account_counts()
        await self._storage.async_save_accounts(self.account_states)
        if created:
            self._notify_new_account(account)
            async_dispatcher_send(
                self.hass,
                accounts_changed_signal(self.entry.entry_id),
            )
        async_dispatcher_send(
            self.hass,
            account_update_signal(
                self.entry.entry_id,
                account.provider,
                account.account_key,
            ),
        )
        async_dispatcher_send(
            self.hass,
            provider_update_signal(self.entry.entry_id, account.provider),
        )

    def _update_codex_record_token(self, account_id: str, auth: CodexAuth) -> None:
        """Persist a rotated Codex token without logging its contents."""
        options = getattr(self.entry, "options", {})
        accounts = []
        for current_record in options.get("codex_accounts", []):
            record = current_record
            if record.get("account_id") == account_id:
                record = {
                    **record,
                    "token": {
                        "access_token": auth.access_token,
                        "refresh_token": auth.refresh_token,
                        "account_id": account_id,
                    },
                }
            accounts.append(record)
        new_options = {**options, "codex_accounts": accounts}
        self.hass.config_entries.async_update_entry(self.entry, options=new_options)


def _metadata_compare(account: AccountState | None) -> dict[str, Any] | None:
    """Return persisted fields that should trigger a storage save."""
    if account is None:
        return None

    data = account.persisted_metadata()
    data.pop("request_count", None)
    data.pop("last_seen_at", None)
    return data
