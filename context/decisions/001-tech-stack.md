# Decision: Home Assistant Integration Architecture

## Context

The project is distributed as a Home Assistant custom integration and runs
inside Home Assistant's Python environment. It also supplies a small frontend
dashboard card.

## Decision

Use Python 3.14 and Home Assistant's integration APIs for runtime, config flows,
entities, webhook handling, persistent storage, and frontend registration. Use
plain JavaScript for the bundled Lovelace card. Pin Home Assistant 2026.6.0 in
the development project and declare the integration's supported dependencies
through its manifest.

## Rationale

This keeps the integration aligned with Home Assistant's lifecycle, entity
registry, config-entry, and frontend mechanisms. The repository has no separate
runtime package dependencies; development tools are managed with `uv`.

## Alternatives Considered

Alternatives are not documented in the existing codebase. Inferred alternatives
include a standalone service or frontend framework; neither matches the current
in-process integration and compact card implementation.

## Outcomes

Outcomes to be documented as the project evolves.

## Related

- [Project Intent](../intent/project-intent.md)
- [Webhook Telemetry](../intent/feature-webhook-telemetry.md)
- [Direct Codex Account Connection](../intent/feature-codex-account-connection.md)
- [Account Usage and Health Entities](../intent/feature-account-entities.md)
- [AI Usage Windows Dashboard Card](../intent/feature-lovelace-card.md)

## Status

- **Created**: 2026-12-14 (Phase: Intent)
- **Status**: Accepted
- **Note**: Documented from existing implementation
