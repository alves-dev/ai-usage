# Pattern: Provider Adapter

## Description

Keep provider-specific parsing and collection behind focused provider handlers
or clients while passing normalized account information to shared runtime code.

## When to Use

Use this pattern when adding support for a provider or changing how one
provider's account data is collected.

## Pattern

Implement the shared payload-handler contract for webhook providers. Keep direct
Codex authentication and API communication in its client and account modules;
convert provider responses to normalized windows before updating shared state.

## Example

```python
class CodexPayloadHandler(ProviderPayloadHandler):
    """Validate and interpret Codex collector data."""

    provider = PROVIDER_CODEX

    def validate(self, payload: Mapping[str, Any]) -> PayloadEnvelope:
        return self._validate_provider_payload(payload)
```

The example is representative. Check the provider module for the current
method names and implementation.

## Files Using This Pattern

- `custom_components/ai_usage/providers/base.py` — common handler contract.
- `custom_components/ai_usage/providers/codex.py` — Codex webhook handler.
- `custom_components/ai_usage/providers/ollama_cloud.py` — Ollama Cloud handler.
- `custom_components/ai_usage/codex_client.py` — direct Codex HTTP client.
- `custom_components/ai_usage/codex_usage.py` — converts Codex usage response.

## Related

- [Decision: Direct Codex OAuth and polling](../../decisions/003-codex-connection.md)
- [Direct Codex Account Connection](../../intent/feature-codex-account-connection.md)
- [Webhook Telemetry](../../intent/feature-webhook-telemetry.md)

## Status

- **Created**: 2026-12-14
- **Status**: Active
