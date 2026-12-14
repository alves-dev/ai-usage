# Pattern: Lovelace Card and Editor

## Description

Bundle a custom dashboard card and its visual configuration editor with the
integration, registering the JavaScript module through Home Assistant.

## When to Use

Use this pattern when a capability benefits from a reusable dashboard view and
the integration should provide it without a separate manual resource setup.

## Pattern

Implement the card as a browser custom element, define its configuration schema
and editor separately, and register the bundled static resource through the
integration's frontend setup. Keep card entity configuration generic.

## Example

```javascript
class AIUsageWindowsCard extends HTMLElement {
  setConfig(config) {
    this.config = config;
    this.render();
  }
}

customElements.define("ai-usage-windows-card", AIUsageWindowsCard);
```

## Files Using This Pattern

- `custom_components/ai_usage/lovelace/ai-usage-windows-card.js` — card and
  visual editor custom elements.
- `custom_components/ai_usage/lovelace.py` — registers the resource.

## Related

- [AI Usage Windows Dashboard Card](../../intent/feature-lovelace-card.md)
- [Home Assistant integration architecture](../../decisions/001-tech-stack.md)
- [Lovelace JavaScript coverage](../../decisions/004-lovelace-javascript-coverage.md)

## Status

- **Created**: 2026-12-14
- **Status**: Active
