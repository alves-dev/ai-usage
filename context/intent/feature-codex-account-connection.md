# Feature: Direct Codex Account Connection

## What

Allow a user to connect a Codex account to Home Assistant and receive refreshed
usage information for that account.

## Why

Users can see their Codex usage without configuring and maintaining an external
collector.

## Acceptance Criteria

- [x] A user can start and complete the account connection flow.
- [x] Connected account usage refreshes periodically and appears as account
  entities.
- [x] Users can remove connected accounts and their saved integration data.

## Related

- [Project Intent](project-intent.md)
- [Decision: Home Assistant integration architecture](../decisions/001-tech-stack.md)
- [Decision: Direct Codex OAuth and polling](../decisions/003-codex-connection.md)
- [Pattern: Provider adapter](../knowledge/patterns/provider-adapter.md)

## Status

- **Created**: 2026-12-14 (Phase: Intent)
- **Status**: Active (already implemented)
