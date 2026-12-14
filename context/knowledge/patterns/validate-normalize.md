# Pattern: Validate Then Normalize Provider Payloads

## Description

Validate untrusted payload structure and values before converting them into the
typed shared envelope used by ingestion.

## When to Use

Use this approach when adding or changing external collector payload handling.

## Pattern

Keep top-level contract validation in `validation.py`; dispatch provider-specific
fields to a provider handler. Raise a contract error for invalid input, and
return normalized model objects for valid input.

## Example

```python
async def async_ingest_payload(self, payload: object, *, received_at,
                               transport: str, context=None) -> IngestResult:
    try:
        envelope = validate_payload(payload)
    except PayloadValidationError as err:
        result = IngestResult(
            ok=False,
            http_status=err.http_status,
            ingest_status=err.ingest_status,
            provider=err.provider,
            message=err.message,
        )
        await self._runtime.async_record_ingest_result(result, ingest_context)
        return result
```

This is the validation/error-handling structure used by
`AIUsageIngestionService.async_ingest_payload`; surrounding context setup is
omitted for focus.

## Files Using This Pattern

- `custom_components/ai_usage/validation.py` — validates the shared envelope.
- `custom_components/ai_usage/providers/` — exposes provider metadata and
  provider-specific contract helpers.

## Related

- [Decision: Normalized provider payload contract](../../decisions/002-normalized-payload.md)
- [Webhook Telemetry](../../intent/feature-webhook-telemetry.md)

## Status

- **Created**: 2026-12-14
- **Status**: Active
