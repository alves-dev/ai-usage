"""Tests for Codex usage normalization."""

from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

_MODULE_PATH = (
    Path(__file__).parents[1] / "custom_components" / "ai_usage" / "codex_usage.py"
)
_SPEC = spec_from_file_location("ai_usage_codex_usage", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_CODEX_USAGE = module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _CODEX_USAGE
_SPEC.loader.exec_module(_CODEX_USAGE)

normalize_codex_usage = _CODEX_USAGE.normalize_codex_usage


def test_normalize_codex_usage_maps_primary_secondary_and_additional_windows():
    payload = {
        "plan_type": "pro",
        "rate_limit": {
            "primary_window": {
                "used_percent": 25,
                "limit_window_seconds": 18000,
                "reset_at": 1_800_000_000,
                "limit_reached": False,
            },
            "secondary_window": {
                "used_percent": 50,
                "limit_window_seconds": 604800,
                "reset_at": 1_800_600_000,
                "limit_reached": False,
            },
        },
        "additional_rate_limits": [
            {
                "limit_id": "spark",
                "limit_name": "Spark",
                "rate_limit": {
                    "primary_window": {
                        "used_percent": 90,
                        "limit_window_seconds": 86400,
                        "reset_at": 1_800_900_000,
                        "limit_reached": False,
                    }
                },
            }
        ],
    }

    result = normalize_codex_usage(payload)

    assert result["plan"]["type"] == "pro"
    assert [window["id"] for window in result["windows"]] == [
        "primary_window",
        "secondary_window",
        "spark_primary_window",
    ]
    assert result["windows"][0]["used_percent"] == 25  # noqa: PLR2004


def test_normalize_codex_usage_ignores_missing_windows():
    result = normalize_codex_usage({"rate_limit": {"primary_window": None}})

    assert result["windows"] == []
