"""Tests for Codex authentication and usage client helpers."""

from __future__ import annotations

from custom_components.ai_usage.codex_client import CodexOAuthState


def test_oauth_state_builds_pkce_authorization_url():
    oauth = CodexOAuthState.create("http://127.0.0.1:1455/auth/callback")

    url = oauth.authorization_url()

    assert "auth.openai.com/oauth/authorize" in url
    assert "code_challenge_method=S256" in url
    assert f"state={oauth.state}" in url
    assert "redirect_uri=http%3A%2F%2F127.0.0.1%3A1455%2Fauth%2Fcallback" in url


def test_oauth_state_uses_s256_challenge():
    oauth = CodexOAuthState("state", "verifier")

    assert oauth.code_challenge == "iMnq5o6zALKXGivsnlom_0F5_WYda32GHkxlV7mq7hQ"
