
<p align="center">
   <img src="custom_components/ai_usage/brand/dark_logo.png" alt="AI Usage" width="254">
</p>

<p align="center">
  <strong>Track AI service usage inside Home Assistant.</strong>
</p>

![Version](https://img.shields.io/badge/Version-2026.12.0-41BDF5?style=flat-square)
![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.4%2B-41BDF5?logo=homeassistant)
![Marketplace](https://img.shields.io/badge/Marketplace-Default%20Repository-18BC9C?style=flat-square)
[![Quality Gate](https://sonar.alves-dev.com/api/project_badges/measure?project=ai-usage&metric=alert_status)](https://sonar.alves-dev.com/dashboard?id=ai-usage)
[![Coverage](https://sonar.alves-dev.com/api/project_badges/measure?project=ai-usage&metric=coverage)](https://sonar.alves-dev.com/dashboard?id=ai-usage)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=alves-dev&repository=ai-usage&category=integration)

See the [Home Assistant compatibility matrix](docs/compatibility.md) for tested
integration and Home Assistant version combinations.

## What It Is

AI Usage brings AI plan usage into Home Assistant. Connect a Codex account
directly, or feed usage data from supported external collectors through a
webhook. Both paths create account devices and sensors for dashboards,
automations, and history.

It is designed for simple dashboard questions:

- Can my account still use the service?
- How much of the current limit has been used?
- When does the limit reset?
- Did a collector stop sending data?
- How many AI accounts does Home Assistant know about?

Webhook payloads currently support Codex and Ollama Cloud; the payload contract
allows other providers to be added:

<p>
   <img src="docs/images/tools-supports.png" alt="Supported AI usage providers" width="774">
</p>

## How It Works

There are two independent collection methods. You can use direct Codex
connection and webhook collectors at the same time:

| Method | Setup | Data path |
|---|---|---|
| **Codex account connection** | Start **Connect Codex account** from the integration header and follow the sign-in instructions. | Home Assistant polls Codex and creates a device for the connected account. |
| **Webhook collector** | Configure a webhook ID, then point a browser extension, script, or other collector at its webhook URL. | The collector sends a normalized payload that AI Usage validates and turns into account entities. |

![AI Usage supports direct Codex connection and webhook collectors](docs/images/flow.svg)

### Connect a Codex account

First add **AI Usage** from **Settings > Devices & services > Add integration**
and enter a webhook ID. This creates the integration entry; the webhook is
available if you want to use external collectors. Then click
**Connect Codex account** beside **Add entry** in the integration header and
follow the guided sign-in flow.

If the browser returns to a local callback address and shows a connection
error, copy the full URL from the address bar, return to Home Assistant, and
paste it into the form. The URL contains a temporary authorization code; do not
share it. The connected account is polled automatically. Access and refresh
tokens are stored with the integration configuration and are never written to
logs.

The integration header also provides **Remove connected Codex accounts** and
**Change webhook ID**. Removing accounts clears their saved connection data
and removes their account devices and entities from Home Assistant. The remove
action stays available with no connected accounts and explains when there is
nothing to remove.

Direct Codex collection uses endpoints also used by Codex/ChatGPT clients. OpenAI
may change them, which could require an integration update.

### Use a webhook collector

The webhook supports external collectors such as the
[AI Usage browser extension](https://github.com/alves-dev/ai-usage-extension),
local scripts, or your own implementation. They send a normalized payload to
Home Assistant; see the [payload contract](docs/payload-contract.md) for its
schema.

## What You See In Home Assistant

AI Usage creates a main webhook device and a device for each account. Account
sensors show provider status, plan, usage, remaining capacity, limit state, and
reset time. Diagnostic sensors can be enabled when you need to investigate
collector errors or stale data. Accounts connected directly through Codex
appear as devices without waiting for an external collector to send a payload.

Direct Codex accounts also include
`sensor.usage_limit_resets_available`, which reports available usage resets and
their details. For the complete list of entities and their behavior, see the
[device and sensor contract](docs/device-and-sensor-contract.md).

## Lovelace Card

The repository includes a provider-agnostic card for the normalized window
entities. It shows remaining capacity, usage, reset countdowns, limit states,
and the overall account availability. The progress bar represents consumed
capacity, while the percentage displayed on the right represents capacity
remaining.

![AI Usage Windows card example](docs/images/card-example.png)

### Setup

After an account exists through a webhook payload or a direct Codex connection,
add **AI Usage Windows** from the dashboard card picker. The integration serves and
registers the card automatically; no JavaScript copy or manual Lovelace
resource is required. Restart Home Assistant after installing or updating the
integration so the frontend loads the bundled module. Select the account
sensor, availability sensor, and the entities for each window. The visual
editor lets you select entities directly from Home Assistant, without editing
YAML.

Example:

```yaml
type: custom:ai-usage-windows-card
title: Codex
account_entity: sensor.account
availability_entity: binary_sensor.available
windows:
  - label: 5-hour window
    used_entity: sensor.window_short_used_percent
    available_entity: sensor.window_short_available_percent
    limit_entity: binary_sensor.window_short_limit_reached
    reset_entity: sensor.window_short_reset_at
  - label: Weekly window
    used_entity: sensor.window_long_used_percent
    available_entity: sensor.window_long_available_percent
    limit_entity: binary_sensor.window_long_limit_reached
    reset_entity: sensor.window_long_reset_at
```

The card supports any number of windows and adapts to mobile layouts. Each
window displays its label, remaining percentage, consumed percentage, reset
status, and reset time. The entity ID is the stable technical identity; the
configured label is only the visible name. Use
`warning_threshold` and `critical_threshold` to customize the visual warning
levels; their defaults are `40` and `15` percent remaining.

## Marketplace availability

AI Usage is available in Marketplace's default catalog. Search for AI Usage
under AI models and select Install. The repository also retains hacs.json
for catalog validation.

<!-- ha-marketplace:exclude-start -->
## Installation from GitHub

Open the repository directly in your Home Assistant instance using the button
above. For manual installation, copy custom_components/ai_usage into your Home
Assistant configuration's custom_components/ directory and restart Home
Assistant.
<!-- ha-marketplace:exclude-end -->

## Configuration

After installing and restarting:

1. Open **Settings > Devices & services**.
2. Click **Add Integration**.
3. Search for **AI Usage**.
4. Enter a **Webhook endpoint ID** to create the integration entry. This also
   enables webhook collectors; you can connect Codex directly from the entry
   header without setting up an external collector.

The ID becomes part of the webhook URL. If the ID is:

```text
ia-tool-usage
```

the URL will be:

```text
http://YOUR_HOME_ASSISTANT:8123/api/webhook/ia-tool-usage
```

Treat this ID as a secret. Use a long value that is hard to guess.

## After Configuration

Webhook account sensors appear after the first valid payload arrives. If no
webhook account appears yet, check that your collector sent a payload
successfully. A directly connected Codex account is created after sign-in and
its first usage refresh succeeds.

For webhook setup, the integration header's **Change webhook ID** action lets
you update the endpoint ID later. The **Connect Codex account** and **Remove
connected Codex accounts** actions manage direct Codex connections.

## Privacy

AI Usage is designed to avoid sensitive identifiers in internal sensor IDs.

- Real email addresses are not used directly in `unique_id`.
- Raw webhook payloads are not stored.
- The webhook ID should be treated as a secret.
- Examples and tests should use synthetic data.

## Technical Documentation

- [Payload contract](docs/payload-contract.md)
- [Device and sensor contract](docs/device-and-sensor-contract.md)
- [AI Usage browser extension](https://github.com/alves-dev/ai-usage-extension)
- [Home Assistant compatibility](docs/compatibility.md)
- [Contributor guide](docs/development.md)
- [Changelog](CHANGELOG.md)
