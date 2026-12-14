# Decision: Normalized Provider Payload Contract

## Context

The integration accepts reports from distinct providers and needs stable
downstream account and entity behavior even when provider payloads differ.

## Decision

Use a versioned normalized payload contract (currently schema `2.0`) with
collector metadata, account identity data, provider status, and normalized usage
windows. Keep provider-specific validation and interpretation behind handlers.

## Rationale

The shared contract lets ingestion and entity logic operate on a common shape,
while provider handlers retain responsibility for provider-specific details.
The existing payload and sensor contract docs describe this structure.

## Alternatives Considered

Alternatives are not documented in the existing codebase. A provider-specific
payload directly consumed throughout runtime is an inferred alternative, but
would duplicate provider branching in shared ingestion and entity code.

## Outcomes

Outcomes to be documented as the project evolves.

## Related

- [Project Intent](../intent/project-intent.md)
- [Webhook Telemetry](../intent/feature-webhook-telemetry.md)
- [Account Usage and Health Entities](../intent/feature-account-entities.md)
- [Validate then normalize provider payloads](../knowledge/patterns/validate-normalize.md)
- [Ingestion pipeline](../knowledge/patterns/ingestion-pipeline.md)
- [Dynamic account entities](../knowledge/patterns/dynamic-account-entities.md)

## Status

- **Created**: 2026-12-14 (Phase: Intent)
- **Status**: Accepted
- **Note**: Documented from existing implementation
