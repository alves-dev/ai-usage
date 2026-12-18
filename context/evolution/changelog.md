# Context Mesh Changelog

## [Current State] - Context Mesh Added

### Existing Features Documented

- Webhook telemetry for normalized provider usage reports.
- Direct Codex account connection and usage refresh.
- Account usage, availability, reset, and health entities.
- Configurable AI Usage Windows Lovelace card.

### Tech Stack Documented

- Python 3.14 and Home Assistant integration APIs.
- Plain JavaScript custom Lovelace card.
- `uv`, pytest, pytest-asyncio, pytest-cov, and Ruff for development.

### Patterns Identified

- Validate and normalize incoming provider payloads.
- Shared ingestion pipeline and persisted account state.
- Provider-specific adapters with shared account state.
- Dynamic account and usage-window entities.
- Bundled Lovelace card with visual editor.

---

*Context Mesh added: 2026-12-14.*
*This file records the state documented from the existing codebase.*
*Future context changes will be recorded below.*

## 2026-12-18 — Hassfest metadata validation

- Aligned manifest keys with Hassfest's required ordering.
- Removed angle-bracket placeholder syntax from webhook translation text so it
  is not interpreted as HTML.

## 2026-12-18 — Periodic direct Codex collection

- Centralized direct Codex polling into one entry-level timer that reads the
  current connected-account options on every interval.
- Preserved the immediate refresh at setup and added coverage for the periodic
  callback and timer cleanup.
- Changed the default direct Codex collection interval to 60 seconds.

## 2026-12-14 — SonarQube quality findings

- Refactored the webhook runtime setup and presentation helpers to reduce
  complexity while preserving Home Assistant callback and sensor behavior.
- Removed redundant exception types, clarified a shadowing local name, and
  consolidated repeated sensor icon values.
- Simplified nested card expressions and updated the browser globals and string
  escaping calls flagged by SonarQube.
- Split registry account discovery into focused helpers, removed the remaining
  Sonar findings, and added focused provider and entity setup tests.
- Added Node tests and LCOV reporting for the Lovelace card, and configured the
  Sonar workflow to import both JavaScript and Python coverage.
- Local coverage is 87% for Python and 100% of JavaScript card lines; all 115
  Python tests and the JavaScript tests pass.
