"""Config and options flows for AI Usage."""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import parse_qs, urlparse

from homeassistant import config_entries
from homeassistant.components import webhook
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .codex_auth import CodexAuth
from .codex_client import CodexApiError, CodexClient
from .codex_oauth import CodexOAuthImplementation
from .const import CONF_WEBHOOK_ID, DOMAIN

_LOGGER = logging.getLogger(__name__)

_WEBHOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
CONF_CODEX_ACCOUNTS = "codex_accounts"
CONF_COLLECTION_INTERVAL = "collection_interval"
DEFAULT_COLLECTION_INTERVAL = 300
SUBENTRY_CONNECT_CODEX = "connect_codex"
SUBENTRY_REMOVE_CODEX = "remove_codex"
SUBENTRY_WEBHOOK = "webhook"


class AIUsageConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle an AI Usage config flow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._suggested_webhook_id: str | None = None
        self._target_entry = None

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

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, _config_entry: config_entries.ConfigEntry
    ) -> dict[str, type[config_entries.ConfigSubentryFlow]]:
        """Add direct actions to the integration page header."""
        return {
            SUBENTRY_CONNECT_CODEX: AIUsageActionSubentryFlow,
            SUBENTRY_REMOVE_CODEX: AIUsageActionSubentryFlow,
            SUBENTRY_WEBHOOK: AIUsageActionSubentryFlow,
        }

    async def async_step_reconfigure(self, user_input: dict | None = None):
        """Change the webhook endpoint from Home Assistant's Reconfigure button."""
        entry = self._get_reconfigure_entry()
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_mismatch()

        self._target_entry = entry
        return await self.async_step_reconfigure_webhook(user_input)

    async def async_step_reconfigure_webhook(self, user_input: dict | None = None):
        """Change the webhook ID from the integration Reconfigure action."""
        entry = self._target_entry or self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            webhook_id = _clean_webhook_id(user_input[CONF_WEBHOOK_ID])
            if webhook_id is None:
                errors[CONF_WEBHOOK_ID] = "invalid_webhook_id"
            else:
                return self.async_update_and_abort(
                    entry,
                    data_updates={CONF_WEBHOOK_ID: webhook_id},
                )
        return self.async_show_form(
            step_id="reconfigure_webhook",
            data_schema=_webhook_schema(entry.data[CONF_WEBHOOK_ID]),
            errors=errors,
        )

    def _default_webhook_id(self) -> str:
        """Return a stable generated webhook ID for this flow instance."""
        if self._suggested_webhook_id is None:
            self._suggested_webhook_id = webhook.async_generate_id()
        return self._suggested_webhook_id


class AIUsageActionSubentryFlow(config_entries.ConfigSubentryFlow):
    """Provide direct integration-page actions without creating subentries."""

    def __init__(self) -> None:
        """Initialize action flow state."""
        self._oauth: CodexOAuthImplementation | None = None
        self._oauth_state: str | None = None
        self._authorize_url: str | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Start the action selected from the integration page header."""
        if self._subentry_type == SUBENTRY_CONNECT_CODEX:
            return await self._async_step_connect_codex()
        if self._subentry_type == SUBENTRY_REMOVE_CODEX:
            return await self._async_step_remove_codex(user_input)
        if self._subentry_type == SUBENTRY_WEBHOOK:
            return await self._async_step_webhook(user_input)
        return self.async_abort(reason="unknown_action")

    async def _async_step_connect_codex(self):
        """Show the OAuth link and callback instructions."""
        self._oauth = CodexOAuthImplementation(self.hass)
        self._authorize_url = await self._oauth.async_generate_authorize_url(
            self.flow_id
        )
        self._oauth_state = parse_qs(urlparse(self._authorize_url).query).get(
            "state", [None]
        )[0]
        return self.async_show_form(
            step_id="codex_auth",
            data_schema=_callback_schema(),
            description_placeholders={"authorize_url": self._authorize_url},
        )

    async def async_step_codex_auth(self, user_input: dict[str, Any] | None = None):
        """Validate the copied callback and connect the account."""
        errors: dict[str, str] = {}
        if user_input is not None:
            callback_url = user_input["callback_url"].strip()
            parsed = urlparse(callback_url)
            query = parse_qs(parsed.query)
            if (
                parsed.scheme != "http"
                or parsed.netloc != "127.0.0.1:1455"
                or parsed.path != "/auth/callback"
                or not query.get("code")
            ):
                errors["callback_url"] = "invalid_codex_callback"
            elif query.get("state", [None])[0] != self._oauth_state:
                errors["callback_url"] = "invalid_codex_state"
            else:
                return await self._async_finish_codex_connection(query["code"][0])

        return self.async_show_form(
            step_id="codex_auth",
            data_schema=_callback_schema(),
            errors=errors,
            description_placeholders={"authorize_url": self._authorize_url or ""},
        )

    async def _async_finish_codex_connection(self, code: str):
        """Validate the new account, persist it, and reload AI Usage."""
        entry = self._get_entry()
        try:
            token = await self._oauth.async_resolve_external_data(
                {
                    "code": code,
                    "state": {"redirect_uri": self._oauth.redirect_uri},
                }
            )
            auth = CodexAuth(
                access_token=token["access_token"],
                refresh_token=token["refresh_token"],
                account_id=token.get("account_id"),
            )
            usage = await CodexClient(async_get_clientsession(self.hass)).fetch_usage(
                auth
            )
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
        }
        options = dict(entry.options)
        accounts = [
            item
            for item in options.get(CONF_CODEX_ACCOUNTS, [])
            if item.get("account_id") != account_id
        ]
        accounts.append(account)
        options[CONF_CODEX_ACCOUNTS] = accounts
        options.setdefault(CONF_COLLECTION_INTERVAL, DEFAULT_COLLECTION_INTERVAL)
        self.hass.config_entries.async_update_entry(entry, options=options)
        return self.async_abort(reason="codex_account_connected")

    async def _async_step_remove_codex(self, user_input: dict[str, Any] | None = None):
        """Remove the selected connected Codex accounts."""
        entry = self._get_entry()
        accounts = entry.options.get(CONF_CODEX_ACCOUNTS, [])
        if not accounts:
            return self.async_abort(reason="no_codex_accounts")
        account_options = []
        for item in accounts:
            if not isinstance(item, dict) or not isinstance(
                item.get("account_id"), str
            ):
                continue
            account_options.append(
                selector.SelectOptionDict(
                    value=item["account_id"],
                    label=item.get("label") or item["account_id"],
                )
            )
        if not account_options:
            return self.async_abort(reason="no_codex_accounts")
        if user_input is not None:
            selected = set(user_input["account_ids"])
            options = dict(entry.options)
            options[CONF_CODEX_ACCOUNTS] = [
                item for item in accounts if item.get("account_id") not in selected
            ]
            runtime = self.hass.data.get(DOMAIN, {}).get(entry.entry_id)
            if runtime is not None:
                await runtime.async_remove_codex_accounts(selected)
            self.hass.config_entries.async_update_entry(entry, options=options)
            return self.async_abort(reason="codex_accounts_removed")

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required("account_ids"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=account_options,
                            multiple=True,
                        )
                    )
                }
            ),
        )

    async def _async_step_webhook(self, user_input: dict[str, Any] | None = None):
        """Change the webhook ID from its integration-page button."""
        entry = self._get_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            webhook_id = _clean_webhook_id(user_input[CONF_WEBHOOK_ID])
            if webhook_id is None:
                errors[CONF_WEBHOOK_ID] = "invalid_webhook_id"
            else:
                self.hass.config_entries.async_update_entry(
                    entry,
                    data={**entry.data, CONF_WEBHOOK_ID: webhook_id},
                )
                return self.async_abort(reason="webhook_updated")

        return self.async_show_form(
            step_id="user",
            data_schema=_webhook_schema(entry.data[CONF_WEBHOOK_ID]),
            errors=errors,
        )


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


def _callback_schema() -> vol.Schema:
    """Return the form for a copied local OAuth callback URL."""
    return vol.Schema({vol.Required("callback_url"): str})


def _clean_webhook_id(value: object) -> str | None:
    """Validate and normalize the configured webhook ID."""
    if not isinstance(value, str):
        return None

    webhook_id = value.strip()
    if not _WEBHOOK_ID_PATTERN.fullmatch(webhook_id):
        return None

    return webhook_id
