# Feature: AI Usage Windows Dashboard Card

## What

Provide a configurable dashboard card that summarizes usage windows and overall
account availability.

## Why

Users can compare remaining capacity, usage, reset timing, and limits at a glance
without assembling the same presentation from separate dashboard elements.

## Acceptance Criteria

- [x] The card can display a selected account and any number of usage windows.
- [x] The visual editor allows entity and display-threshold configuration.
- [x] The card adapts to mobile layouts.

## Related

- [Project Intent](project-intent.md)
- [Decision: Home Assistant frontend card delivery](../decisions/001-tech-stack.md)
- [Decision: Lovelace JavaScript coverage](../decisions/004-lovelace-javascript-coverage.md)
- [Pattern: Lovelace card and editor](../knowledge/patterns/lovelace-card.md)

## Status

- **Created**: 2026-12-14 (Phase: Intent)
- **Status**: Active (already implemented)
