# Changelog

All user-relevant changes to this project are documented in this file.

---
## Unreleased

### Fixed

- Corrected manifest key ordering and webhook help text so Hassfest validation
  accepts the integration metadata and translations.

## [2026.12.1] - 2026-12-18

### Changed

- Refresh direct Codex account usage every 60 seconds by default.
- Apply the 60-second interval to existing connections that still have the
  previous 300-second default.
- Centralize periodic polling per config entry and use current account options
  for each refresh cycle.

## [2026.12.0] - 2026-12-14

### Added

- Added Codex Account Connection with OAuth and periodic usage collection.
- Added dedicated Codex account devices and normalized usage-window entities.
- Added a Codex Usage limit resets sensor with available reset count and expiry
  details.
- Added direct integration-header actions for connecting/removing Codex accounts
  and changing the webhook ID.

### Changed

- Kept webhook collection available alongside direct account connections.
- Added Marketplace classification and default-catalog installation guidance.

### Fixed

- Read Codex account identifiers from the namespaced OAuth claims used by Codex.
- Classified Codex usage windows by duration so reordered plan windows map to
  the correct sensors.
- Saved rotated OAuth tokens immediately after refresh, including when the
  following usage request fails.
- Replaced the incompatible hosted OAuth redirect with a guided local callback
  flow available from the integration's Reconfigure action.
- Moved Codex account connection and removal out of the Options Flow.
- Used Home Assistant config subentry flows to expose account actions beside
  Add entry; reconfigure now opens the webhook field directly.
- Removed persisted Codex account state, entities, and devices when disconnecting
  an account, including accounts left by an earlier removal; kept the removal
  action handler available after config updates.
- Fixed webhook action text that Home Assistant treated as an untranslated
  placeholder.

## [2026.8.1] - 2026-08-21

### Fixed

- Redacted webhook IDs from invalid-payload logs and sensor state attributes.
- Moved provider image and Lovelace card file checks off the event loop.
- Updated account devices to reference their parent device by registry ID.

## [2026.8.0] - 2026-08-12

### Changed

- Replaced the provider-specific payload with schema `2.0`, using
  `collector_data`, `account_data.id` and normalized `usage_data.windows`.
- Replaced Codex/Ollama-specific usage entities with dynamic window entities.
- The integration now derives available percentage and account availability
  from normalized windows.
- Provider metadata and entity images are resolved internally from the
  provider identifier; `provider_data` is no longer part of the payload.

### Added

- Added `scripts/manual_collector.py` and its usage documentation for manual
  webhook testing.
- Added the AI Usage Windows Lovelace card to the integration and registered it
  automatically in the Home Assistant frontend.


For earlier releases, see the [legacy changelog](docs/legacy-changelog.md).
