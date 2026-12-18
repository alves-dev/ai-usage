# Decision: Direct Codex OAuth and Polling

## Context

Users need an option to collect Codex account usage without an external
collector. The account service exposes authenticated usage endpoints.

## Decision

Connect accounts through Home Assistant's local OAuth flow with PKCE, store
account credentials with config-entry data, and refresh usage through an
account connection service on a periodic schedule. Normalize responses into the
shared account state model.

## Rationale

The local callback flow fits a self-hosted Home Assistant installation, and
Home Assistant's OAuth helpers manage the authorization lifecycle. Polling
produces account state compatible with webhook-fed state and entities.
Implementation and provider endpoint behavior are documented in source; some
rationale is inferred.

## Alternatives Considered

Alternatives are not documented in the existing codebase. An external collector
is available as a separate collection path; it does not provide direct account
connection.

## Outcomes

- Direct Codex collection now uses one entry-level Home Assistant interval
  callback. The callback reads the current configured accounts and schedules a
  refresh for each one, while setup still performs an immediate refresh.
- Centralizing the timer avoids one callback per account retaining an old
  options record after a configuration update and makes periodic collection
  independently testable.
- The default collection interval is one minute, matching the minimum
  supported interval so newly connected accounts receive timely updates.
- The previous implicit default of 300 seconds is interpreted as the new
  60-second default, so existing connections also adopt the shorter interval.

## Related

- [Project Intent](../intent/project-intent.md)
- [Direct Codex Account Connection](../intent/feature-codex-account-connection.md)
- [Provider adapter](../knowledge/patterns/provider-adapter.md)

## Status

- **Created**: 2026-12-14 (Phase: Intent)
- **Status**: Accepted
- **Note**: Documented from existing implementation
