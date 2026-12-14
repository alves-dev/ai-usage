# Decision: Lovelace JavaScript Coverage

## Context

The bundled Lovelace card is production JavaScript analyzed by SonarQube, but
the Python coverage report cannot describe its executed lines. Sonar therefore
counts the card's new lines as uncovered.

## Decision

Use Node's built-in test runner for card behavior tests and `c8` to produce an
LCOV report from V8 coverage. Run these tests in the Sonar workflow and import
the LCOV report while retaining the existing Python coverage report.

## Rationale

The card is a single browser module and does not need a separate JavaScript test
framework. Node's runner keeps tests lightweight; `c8` provides the LCOV format
SonarQube accepts for JavaScript and TypeScript coverage.

## Alternatives Considered

- Excluding the Lovelace bundle from coverage would hide untested production
  code and was rejected.
- Converting raw V8 coverage with a project-maintained custom script would add
  coverage-format code that itself needs maintenance.

## Outcomes

The local Node test run reports 100% line coverage for the Lovelace bundle and
produces `coverage-js/lcov.info`. The Sonar workflow now imports this report
alongside Python coverage; server-side quality-gate results remain to be
confirmed by its next analysis.

## Related

- [AI Usage Windows Dashboard Card](../intent/feature-lovelace-card.md)
- [Lovelace card and editor pattern](../knowledge/patterns/lovelace-card.md)
- [Home Assistant integration architecture](001-tech-stack.md)

## Status

- **Created**: 2026-12-14
- **Status**: Accepted
- **Note**: Documented before implementing card coverage.
