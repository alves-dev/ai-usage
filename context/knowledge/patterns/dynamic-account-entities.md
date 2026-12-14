# Pattern: Dynamic Account Entities

## Description

Create and update Home Assistant entities from the integration's current set of
accounts and normalized usage windows.

## When to Use

Use this approach for entities whose existence depends on accounts or usage
windows discovered after initial integration setup.

## Pattern

Represent account data in shared state, derive stable entity identifiers from
provider and account identity, and subscribe entities to state changes. Reconcile
the entity set when accounts change; keep display names separate from stable IDs.

## Example

```python
async_add_entities(
    AIUsageAccountSensor(runtime, entry, provider, account_key, description)
    for provider, account_key, description in descriptions
)
```

The setup callback builds the descriptions from current runtime accounts and
adds matching entities; exact setup details are in `sensor.py`.

## Files Using This Pattern

- `custom_components/ai_usage/sensor.py` — creates integration, account, and
  usage-window sensors.
- `custom_components/ai_usage/binary_sensor.py` — creates health and availability
  binary sensors.
- `custom_components/ai_usage/identity.py` — derives stable account identity.

## Related

- [Decision: Normalized provider payload contract](../../decisions/002-normalized-payload.md)
- [Account Usage and Health Entities](../../intent/feature-account-entities.md)

## Status

- **Created**: 2026-12-14
- **Status**: Active
