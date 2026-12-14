"""Tests for shared provider contract helpers."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from custom_components.ai_usage.providers.base import (
    ProviderContractError,
    parse_datetime,
    require_bool,
    require_iso_datetime,
    require_mapping,
    require_number,
)

VALID_COUNT = 2


def test_require_mapping_and_boolean_validate_values() -> None:
    assert require_mapping({"nested": {"value": 1}}, "nested")["value"] == 1
    assert require_bool({"enabled": False}, "enabled", path="account") is False

    with pytest.raises(ProviderContractError, match="nested must be an object"):
        require_mapping({"nested": None}, "nested")
    with pytest.raises(ProviderContractError, match="enabled must be a boolean"):
        require_bool({"enabled": 1}, "enabled", path="account")


def test_require_number_rejects_bool_and_enforces_bounds() -> None:
    assert (
        require_number(
            {"count": VALID_COUNT}, "count", path="account", minimum=1
        )
        == VALID_COUNT
    )

    for value, options in (
        (True, {}),
        (0, {"minimum": 1}),
        (11, {"maximum": 10}),
    ):
        with pytest.raises(ProviderContractError):
            require_number({"count": value}, "count", path="account", **options)


def test_datetime_helpers_normalize_utc_and_reject_naive_values() -> None:
    expected = datetime(2026, 12, 14, 12, tzinfo=UTC)
    assert parse_datetime("2026-12-14T12:00:00Z") == expected
    assert (
        require_iso_datetime(
            {"collected_at": "2026-12-14T14:00:00+02:00"},
            "collected_at",
            path="account",
        )
        == expected
    )

    for value in (None, "", "not a date", "2026-12-14T12:00:00"):
        with pytest.raises(ProviderContractError):
            require_iso_datetime(
                {"collected_at": value}, "collected_at", path="account"
            )

    with pytest.raises(ValueError, match="must include timezone"):
        parse_datetime("2026-12-14T12:00:00")
