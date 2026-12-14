from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

_MODULE_PATH = (
    Path(__file__).parents[1] / "custom_components" / "ai_usage" / "codex_auth.py"
)
_SPEC = spec_from_file_location("ai_usage_codex_auth", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_CODEX_AUTH = module_from_spec(_SPEC)
sys.modules[_SPEC.name] = _CODEX_AUTH
_SPEC.loader.exec_module(_CODEX_AUTH)

CodexAuthError = _CODEX_AUTH.CodexAuthError
parse_codex_auth = _CODEX_AUTH.parse_codex_auth


def test_parse_codex_auth_extracts_chatgpt_tokens_and_account_id():
    auth = parse_codex_auth(
        {
            "auth_mode": "chatgpt",
            "tokens": {
                "access_token": "access",
                "refresh_token": "refresh",
                "account_id": "account-123",
            },
        }
    )

    assert auth.access_token == "access"
    assert auth.refresh_token == "refresh"
    assert auth.account_id == "account-123"


def test_parse_codex_auth_rejects_non_chatgpt_auth():
    try:
        parse_codex_auth(
            {
                "auth_mode": "apikey",
                "tokens": {
                    "access_token": "access",
                    "refresh_token": "refresh",
                },
            }
        )
    except CodexAuthError as err:
        assert "ChatGPT" in str(err)
    else:
        raise AssertionError("expected CodexAuthError")
