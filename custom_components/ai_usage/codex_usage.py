"""Codex usage normalization."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any


def normalize_codex_usage(
    payload: Mapping[str, Any],
    reset_credits: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Convert current Codex rate-limit data into AI Usage windows."""
    rate_limit = payload.get("rate_limit")
    windows = _windows_from_limit(rate_limit) if isinstance(rate_limit, Mapping) else []

    for item in payload.get("additional_rate_limits") or []:
        if not isinstance(item, Mapping):
            continue
        details = item.get("rate_limit")
        if not isinstance(details, Mapping):
            continue
        windows.extend(
            _windows_from_limit(
                details,
                prefix=str(
                    item.get("limit_name") or item.get("limit_id") or "additional"
                ),
            )
        )

    reset_data = reset_credits or payload.get("rate_limit_reset_credits")
    return {
        "plan": {"type": _string_or_unknown(payload.get("plan_type"))},
        "windows": windows,
        "credits": _credits(payload.get("credits")),
        "provider_data": {
            "codex": {
                "usage_limit_resets": _usage_limit_resets(reset_data),
            }
        },
    }


def _usage_limit_resets(value: object) -> dict[str, Any]:
    """Normalize Codex's provider-specific banked reset data."""
    if not isinstance(value, Mapping):
        return {"available_count": None, "available": []}

    raw_count = value.get("available_count")
    available_count = (
        int(raw_count)
        if isinstance(raw_count, int) and not isinstance(raw_count, bool)
        else None
    )
    credit_records = value.get("credits")
    available_credits = []
    if isinstance(credit_records, list):
        for item in credit_records:
            if not isinstance(item, Mapping) or item.get("status") != "available":
                continue
            available_credits.append(
                {
                    key: item[key]
                    for key in (
                        "reset_type",
                        "title",
                        "description",
                        "granted_at",
                        "expires_at",
                    )
                    if isinstance(item.get(key), str)
                }
            )

    if available_count is None:
        available_count = len(available_credits)
    return {"available_count": available_count, "available": available_credits}


def _windows_from_limit(
    details: Mapping[str, Any],
    *,
    prefix: str = "",
) -> list[dict[str, Any]]:
    windows: list[dict[str, Any]] = []
    for key in ("primary_window", "secondary_window"):
        window = details.get(key)
        if not isinstance(window, Mapping):
            continue
        duration = _number(window.get("limit_window_seconds"))
        used = _number(window.get("used_percent"))
        reset_at = _timestamp(window.get("reset_at"))
        if duration is None or used is None or reset_at is None:
            continue
        window_name = _window_name(duration)
        technical_id = _slug("_".join(part for part in (prefix, window_name) if part))
        windows.append(
            {
                "id": technical_id,
                "label": f"{prefix} {window_name.replace('_', ' ').title()}".strip(),
                "duration_seconds": int(duration),
                "used_percent": used,
                "reset_at": reset_at,
                "limit_reached": bool(window.get("limit_reached", used >= 100)),  # noqa: PLR2004
                "reset_after_seconds": _number(window.get("reset_after_seconds")),
            }
        )
    return windows


def _window_name(duration_seconds: int | float) -> str:
    """Classify a Codex rate window by duration, independent of API position."""
    if duration_seconds <= 6 * 60 * 60:
        return "five_hour_window"
    if duration_seconds >= 24 * 60 * 60:
        return "weekly_window"
    return "window"


def _credits(value: object) -> dict[str, Any] | None:
    if not isinstance(value, Mapping):
        return None
    return {
        "has_credits": bool(value.get("has_credits", False)),
        "unlimited": bool(value.get("unlimited", False)),
        "balance": value.get("balance"),
    }


def _timestamp(value: object) -> str | None:
    if isinstance(value, bool):
        return None
    try:
        timestamp = int(value)  # type: ignore[arg-type]
    except TypeError, ValueError:
        return None
    return datetime.fromtimestamp(timestamp, tz=UTC).isoformat().replace("+00:00", "Z")


def _number(value: object) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _string_or_unknown(value: object) -> str:
    return value.strip() if isinstance(value, str) and value.strip() else "unknown"


def _slug(value: str) -> str:
    result = "".join(char.lower() if char.isalnum() else "_" for char in value)
    return result.strip("_") or "window"
