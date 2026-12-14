"""Config and options flows for AI Usage."""

from __future__ import annotations

import logging
import re
from typing import Any

from homeassistant import config_entries
from homeassistant.components import webhook
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .codex_auth import CodexAuth
from .codex_client import CodexApiError, CodexClient
from .codex_oauth import CodexOAuthImplementation
from .codex_usage import normalize_codex_usage
from .const import CONF_WEBHOOK_ID, DOMAIN

_LOGGER = logging.getLogger(__name__)

_WEBHOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
CONF_CODEX_ACCOUNTS = "codex_accounts"
CONF_COLLECTION_INTERVAL = "collection_interval"
DEFAULT_COLLECTION_INTERVAL = 300


class AIUsageConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle an AI Usage config flow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._suggested_webhook_id: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        """Return the flow used to manage Codex connections."""
        return AIUsageOptionsFlow(config_entry)

    async def async_step_user(self, user_input: dict | None = None):
        """Handle the initial step."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        errors: dict[str, str] = {}
        if user_input is not None:
            webhook_id = _clean_webhook_id(user_input[CONF_WEBHOOK_ID])
            if webhook_id is None:
                errors[CONF_WEBHOOK_ID] = "invalid_webhook_id"
            else:
                return self.async_create_entry(
                    title="AI Usage",
                    data={CONF_WEBHOOK_ID: webhook_id},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_webhook_schema(self._default_webhook_id()),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict | None = None):
        """Allow the webhook endpoint to be reconfigured."""
        entry = self._get_reconfigure_entry()
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_mismatch()

        errors: dict[str, str] = {}
        if user_input is not None:
            webhook_id = _clean_webhook_id(user_input[CONF_WEBHOOK_ID])
            if webhook_id is None:
                errors[CONF_WEBHOOK_ID] = "invalid_webhook_id"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={CONF_WEBHOOK_ID: webhook_id},
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_webhook_schema(entry.data[CONF_WEBHOOK_ID]),
            errors=errors,
        )

    def _default_webhook_id(self) -> str:
        """Return a stable generated webhook ID for this flow instance."""
        if self._suggested_webhook_id is None:
            self._suggested_webhook_id = webhook.async_generate_id()
        return self._suggested_webhook_id


class AIUsageOptionsFlow(config_entries.OptionsFlowWithConfigEntry):
    """Manage internally connected Codex accounts."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        super().__init__(config_entry)
        self._oauth = None
        self._external_data: dict[str, Any] | None = None

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Show connection management actions."""
        if user_input is not None:
            action = user_input["action"]
            if action == "connect_codex":
                self._oauth = CodexOAuthImplementation(self.hass)
                return await self.async_step_codex_auth()
            if action == "remove_codex":
                self._options[CONF_CODEX_ACCOUNTS] = []
                return self.async_create_entry(title="", data=self._options)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required("action"): vol.In(
                        {
                            "connect_codex": "Connect Codex account",
                            "remove_codex": "Remove all Codex accounts",
                        }
                    ),
                }
            ),
        )

    async def async_step_codex_auth(self, user_input: dict[str, Any] | None = None):
        """Start or resume the Codex OAuth authorization."""
        if user_input is not None:
            self._external_data = user_input
            return self.async_external_step_done(next_step_id="codex_creation")

        url = await self._oauth.async_generate_authorize_url(self.flow_id)
        return self.async_external_step(step_id="codex_auth", url=url)

    async def async_step_codex_creation(self, user_input: None = None):
        """Exchange OAuth data and validate the Codex usage endpoint."""
        del user_input
        try:
            token = await self._oauth.async_resolve_external_data(self._external_data)
            session = async_get_clientsession(self.hass)
            auth = CodexAuth(
                access_token=token["access_token"],
                refresh_token=token["refresh_token"],
                account_id=token.get("account_id"),
            )
            usage = await CodexClient(session).fetch_usage(auth)
        except (KeyError, CodexApiError, TypeError, ValueError) as err:
            _LOGGER.warning("Unable to validate Codex account connection: %s", err)
            return self.async_abort(reason="codex_connection_failed")

        account_id = auth.account_id or _usage_account_id(usage)
        if not account_id:
            return self.async_abort(reason="codex_account_unidentified")

        account = {
            "account_id": account_id,
            "label": token.get("email") or account_id,
            "token": {
                "access_token": token["access_token"],
                "refresh_token": token["refresh_token"],
                "expires_in": token.get("expires_in", 3600),
                "expires_at": token.get("expires_at"),
                "account_id": account_id,
            },
            "last_usage": normalize_codex_usage(usage),
        }
        accounts = [
            item
            for item in self._options.get(CONF_CODEX_ACCOUNTS, [])
            if item.get("account_id") != account_id
        ]
        accounts.append(account)
        self._options[CONF_CODEX_ACCOUNTS] = accounts
        self._options.setdefault(CONF_COLLECTION_INTERVAL, DEFAULT_COLLECTION_INTERVAL)
        return self.async_create_entry(title="", data=self._options)


def _usage_account_id(payload: dict[str, Any]) -> str | None:
    """Return a stable account identifier from a usage response."""
    for key in ("account_id", "user_id"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _webhook_schema(default: str) -> vol.Schema:
    """Return the config flow schema."""
    return vol.Schema({vol.Required(CONF_WEBHOOK_ID, default=default): str})


def _clean_webhook_id(value: object) -> str | None:
    """Validate and normalize the configured webhook ID."""
    if not isinstance(value, str):
        return None

    webhook_id = value.strip()
    if not _WEBHOOK_ID_PATTERN.fullmatch(webhook_id):
        return None

    return webhook_id
