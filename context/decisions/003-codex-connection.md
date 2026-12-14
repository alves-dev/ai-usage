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

Outcomes to be documented as the project evolves.

## Related

- [Project Intent](../intent/project-intent.md)
- [Direct Codex Account Connection](../intent/feature-codex-account-connection.md)
- [Provider adapter](../knowledge/patterns/provider-adapter.md)

## Status

- **Created**: 2026-12-14 (Phase: Intent)
- **Status**: Accepted
- **Note**: Documented from existing implementation
