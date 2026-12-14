# Feature: Webhook Telemetry

## What

Accept usage reports from external collectors and reflect valid account data and
collection health in Home Assistant.

## Why

Users can collect telemetry outside Home Assistant, including with browser
extensions or scripts, while keeping a shared view of supported AI accounts.

## Acceptance Criteria

- [x] A configured endpoint accepts collector reports.
- [x] Invalid reports produce a useful ingestion status without creating bad
  account state.
- [x] Valid provider account reports update account and integration status.

## Related

- [Project Intent](project-intent.md)
- [Decision: Home Assistant integration architecture](../decisions/001-tech-stack.md)
- [Decision: Normalized provider payload contract](../decisions/002-normalized-payload.md)
- [Pattern: Validate then normalize provider payloads](../knowledge/patterns/validate-normalize.md)
- [Pattern: Ingestion pipeline](../knowledge/patterns/ingestion-pipeline.md)

## Status

- **Created**: 2026-12-14 (Phase: Intent)
- **Status**: Active (already implemented)
