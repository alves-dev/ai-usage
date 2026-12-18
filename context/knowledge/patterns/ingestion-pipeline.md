# Pattern: Ingestion Pipeline

## Description

Process external or internally collected data through a shared sequence of
validation, identity resolution, state update, persistence, and notification.

## When to Use

Use the shared ingestion service when adding a collection transport or provider
that should update the same account state and entities.

## Pattern

Keep transport-specific parsing at the boundary. Pass a validated envelope and
context to the ingestion service, resolve stable account identity, update
runtime state, persist it, and publish updates for entities.

For internally collected providers, schedule one Home Assistant time-interval
callback per config entry. The callback should read current config-entry
options, schedule each account refresh, and be unsubscribed during unload.
Perform one immediate refresh during setup so entities do not wait for the
first interval.

## Example

```python
result = await ingestion.async_ingest_payload(
    payload,
    received_at=received_at,
    transport="webhook",
    context={"webhook_id": webhook_id},
)
```

## Files Using This Pattern

- `custom_components/ai_usage/runtime.py` — handles webhook requests and
  coordinates updates.
- `custom_components/ai_usage/ingestion.py` — applies validated data to state.
- `custom_components/ai_usage/storage.py` — restores and persists account state.
- `custom_components/ai_usage/runtime.py` — schedules direct Codex collection.

## Related

- [Decision: Normalized provider payload contract](../../decisions/002-normalized-payload.md)
- [Webhook Telemetry](../../intent/feature-webhook-telemetry.md)

## Status

- **Created**: 2026-12-14
- **Status**: Active
