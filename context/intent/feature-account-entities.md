# Feature: Account Usage and Health Entities

## What

Expose integration and account usage, capacity, reset, availability, and
collection-health information as Home Assistant entities.

## Why

Users need a consistent way to inspect AI account limits and detect stale or
failed collection, and to use those signals in Home Assistant automations.

## Acceptance Criteria

- [x] Integration-level entities summarize webhook and known-account state.
- [x] Account entities expose normalized usage windows and account status.
- [x] Availability and problem states are available for automation.

## Related

- [Project Intent](project-intent.md)
- [Decision: Home Assistant integration architecture](../decisions/001-tech-stack.md)
- [Decision: Normalized provider payload contract](../decisions/002-normalized-payload.md)
- [Pattern: Dynamic account entities](../knowledge/patterns/dynamic-account-entities.md)

## Status

- **Created**: 2026-12-14 (Phase: Intent)
- **Status**: Active (already implemented)
