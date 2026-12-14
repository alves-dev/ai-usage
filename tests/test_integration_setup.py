"""Tests for config entry setup and cleanup."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.ai_usage import async_setup_entry, async_unload_entry
from custom_components.ai_usage.const import CONF_WEBHOOK_ID, DOMAIN, PLATFORMS


def _context() -> tuple[SimpleNamespace, SimpleNamespace]:
    hass = SimpleNamespace(
        data={},
        config_entries=SimpleNamespace(
            async_forward_entry_setups=AsyncMock(),
            async_unload_platforms=AsyncMock(return_value=True),
        ),
    )
    entry = SimpleNamespace(
        entry_id="entry-1",
        title="AI Usage",
        data={CONF_WEBHOOK_ID: "synthetic-webhook"},
        add_update_listener=Mock(),
        async_on_unload=Mock(),
    )
    return hass, entry


async def test_entry_setup_and_unload_register_and_remove_webhook() -> None:
    """The integration should forward platforms and release its runtime on unload."""
    hass, entry = _context()
    with (
        patch("custom_components.ai_usage.AIUsageRuntime") as runtime_class,
        patch("custom_components.ai_usage.async_register_card", new=AsyncMock()),
        patch("custom_components.ai_usage.webhook.async_register") as register,
        patch("custom_components.ai_usage.webhook.async_unregister") as unregister,
    ):
        runtime_class.return_value.async_setup = AsyncMock()
        runtime_class.return_value.async_unload = AsyncMock()

        assert await async_setup_entry(hass, entry)
        assert hass.data[DOMAIN][entry.entry_id] is runtime_class.return_value
        register.assert_called_once()
        hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(
            entry, PLATFORMS
        )
        entry.async_on_unload.assert_called_once()

        assert await async_unload_entry(hass, entry)
        unregister.assert_called_once_with(hass, "synthetic-webhook")
        runtime_class.return_value.async_unload.assert_awaited_once()
        assert entry.entry_id not in hass.data[DOMAIN]


async def test_failed_platform_setup_unregisters_webhook_and_runtime() -> None:
    """A partially registered entry should not leave a webhook behind."""
    hass, entry = _context()
    hass.config_entries.async_forward_entry_setups.side_effect = RuntimeError(
        "setup failed"
    )
    with (
        patch("custom_components.ai_usage.AIUsageRuntime") as runtime_class,
        patch("custom_components.ai_usage.async_register_card", new=AsyncMock()),
        patch("custom_components.ai_usage.webhook.async_register"),
        patch("custom_components.ai_usage.webhook.async_unregister") as unregister,
    ):
        runtime_class.return_value.async_setup = AsyncMock()
        with pytest.raises(RuntimeError, match="setup failed"):
            await async_setup_entry(hass, entry)

    unregister.assert_called_once_with(hass, "synthetic-webhook")
    assert entry.entry_id not in hass.data[DOMAIN]
