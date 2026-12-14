# Project Intent: AI Usage

## What

AI Usage is a Home Assistant custom integration that brings AI service account
usage and availability into Home Assistant entities and dashboards.

## Why

Users want to see remaining plan capacity, reset times, account availability,
and collector health in the same place as their other Home Assistant data, and
to use that information in dashboards, history, and automations.

## Current State

The project supports normalized webhook telemetry for Codex and Ollama Cloud,
and direct Codex account connection and polling. It creates integration-level
and per-account entities, persists account state, and includes an installable
Lovelace card. Current release metadata identifies version 2026.12.0.

## Current Features

- [Webhook telemetry ingestion](feature-webhook-telemetry.md)
- [Direct Codex account connection](feature-codex-account-connection.md)
- [Account usage and health entities](feature-account-entities.md)
- [AI Usage Windows dashboard card](feature-lovelace-card.md)

## Status

- **Created**: 2026-12-14 (Phase: Intent)
- **Status**: Active
- **Note**: Generated from existing codebase analysis; rationale is inferred
  where not explicitly documented.
