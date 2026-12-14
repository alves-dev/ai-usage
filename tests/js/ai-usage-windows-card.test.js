import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

class FakeElement {
  constructor(dataset = {}) {
    this.dataset = dataset;
    this.listeners = {};
    this.value = "";
  }

  addEventListener(name, listener) {
    this.listeners[name] = listener;
  }

  emit(name, target = this, detail = {}) {
    this.listeners[name]?.({ target, detail });
  }

  dispatchEvent(event) {
    this.lastEvent = event;
    return true;
  }
}

class FakeRoot {
  constructor() {
    this.card = new FakeElement();
    this.form = new FakeForm();
  }

  querySelector(selector) {
    return selector === "ha-card" ? this.card : this.form;
  }
}

class FakeForm {
  constructor() {
    this.title = new FakeElement({ key: "title" });
    this.label = new FakeElement({ index: "0", field: "label" });
    this.accountPicker = new FakeElement({ key: "account_entity" });
    this.availabilityPicker = new FakeElement({ key: "availability_entity" });
    this.windowPicker = new FakeElement({
      index: "0",
      field: "used_entity",
      domain: "sensor",
    });
    this.removeButton = new FakeElement({ index: "0" });
    this.addButton = new FakeElement();
  }

  set innerHTML(value) {
    this.html = value;
  }

  querySelectorAll(selector) {
    if (selector === "ha-textfield") return [this.title, this.label];
    if (selector === ".entity-picker") {
      return [this.accountPicker, this.availabilityPicker, this.windowPicker];
    }
    if (selector === ".window-field") return [this.label];
    if (selector === ".remove") return [this.removeButton];
    return [];
  }

  querySelector(selector) {
    return selector === ".add" ? this.addButton : null;
  }
}

class FakeHTMLElement extends FakeElement {
  attachShadow() {
    this.shadowRoot = new FakeRoot();
    return this.shadowRoot;
  }
}

const definedElements = new Map();
globalThis.HTMLElement = FakeHTMLElement;
globalThis.customElements = {
  get: (name) => definedElements.get(name),
  define: (name, element) => definedElements.set(name, element),
};
globalThis.customCards = [];
globalThis.document = { createElement: (name) => ({ tagName: name }) };
globalThis.CustomEvent = class {
  constructor(type, options) {
    this.type = type;
    Object.assign(this, options);
  }
};

const cardPath = new URL(
  "../../custom_components/ai_usage/lovelace/ai-usage-windows-card.js",
  import.meta.url,
);
const source = readFileSync(cardPath, "utf8");
vm.runInThisContext(
  `${source}\nglobalThis.cardClasses = { AIUsageWindowsCard, AIUsageWindowsCardEditor };`,
  { filename: cardPath.pathname },
);
const { AIUsageWindowsCard, AIUsageWindowsCardEditor } = globalThis.cardClasses;

function makeHass(overrides = {}) {
  return {
    states: {
      "sensor.account": {
        state: "alice & bob",
        last_updated: new Date(Date.now() - 30_000).toISOString(),
      },
      "binary_sensor.available": { state: "on" },
      "sensor.used": { state: "85" },
      "sensor.available_percent": { state: "15" },
      "binary_sensor.limit": { state: "off" },
      "sensor.reset": {
        state: new Date(Date.now() + 3_600_000).toISOString(),
        last_updated: new Date(Date.now() - 60_000).toISOString(),
      },
      ...overrides,
    },
  };
}

test("card config, grid sizing, rendering and availability states", () => {
  assert.deepEqual(AIUsageWindowsCard.getStubConfig(), {
    type: "custom:ai-usage-windows-card",
    account_entity: "sensor.account",
    availability_entity: "binary_sensor.available",
    windows: [],
  });
  assert.equal(
    AIUsageWindowsCard.getConfigElement().tagName,
    "ai-usage-windows-card-editor",
  );

  const card = new AIUsageWindowsCard();
  assert.equal(card.getCardSize(), 5);
  assert.deepEqual(card.getGridOptions(), {
    rows: 5,
    columns: 6,
    min_rows: 4,
    min_columns: 3,
  });
  assert.throws(() => card.setConfig({ windows: "invalid" }), /window/);
  card.setConfig({
    title: "<Usage>",
    account_entity: "sensor.account",
    availability_entity: "binary_sensor.available",
    windows: [
      {
        label: "Weekly",
        used_entity: "sensor.used",
        available_entity: "sensor.available_percent",
        limit_entity: "binary_sensor.limit",
        reset_entity: "sensor.reset",
      },
    ],
  });
  card.hass = makeHass();
  assert.equal(card.getCardSize(), 5);
  assert.match(card.shadowRoot.card.innerHTML, /&lt;Usage&gt;/);
  assert.match(card.shadowRoot.card.innerHTML, /alice &amp; bob/);
  assert.match(card.shadowRoot.card.innerHTML, /availability available/);
  assert.match(card.shadowRoot.card.innerHTML, /Resets in 1h/);

  card.hass = makeHass({
    "sensor.account": { state: "unknown" },
    "binary_sensor.available": { state: "off" },
  });
  assert.match(card.shadowRoot.card.innerHTML, /availability problem/);
  assert.match(card.shadowRoot.card.innerHTML, /Unavailable/);

  card.hass = makeHass({
    "sensor.account": { state: "Connected" },
    "binary_sensor.available": { state: "off" },
  });
  assert.match(card.shadowRoot.card.innerHTML, /availability offline/);
  assert.match(card.shadowRoot.card.innerHTML, /At limit/);
});

test("card window values, limits, empty state and escaping", () => {
  const card = new AIUsageWindowsCard();
  card.setConfig({ windows: [], show_account: false, show_updated: false });
  card.hass = makeHass();
  assert.match(card.shadowRoot.card.innerHTML, /No usage windows configured/);
  assert.doesNotMatch(card.shadowRoot.card.innerHTML, /<footer>/);
  assert.equal(card._state(undefined), undefined);
  assert.equal(card._number("sensor.used"), 85);
  assert.equal(card._number("missing"), null);
  assert.equal(card._number("sensor.invalid"), null);
  assert.equal(card._number("sensor.nan"), null);
  assert.equal(card._updatedAt(undefined, []), "");
  assert.equal(card._escape(`&<>\'"`), "&amp;&lt;&gt;&#39;&quot;");

  card._config = { critical_threshold: 15, warning_threshold: 40 };
  const makeWindow = (available) =>
    card._window({
      label: "Window",
      used_entity: "sensor.used",
      available_entity: available,
      reset_entity: "sensor.reset",
      limit_entity: "binary_sensor.limit",
    });
  assert.equal(makeWindow("sensor.available_percent").tone, "critical");
  card._hass = makeHass({ "sensor.available_percent": { state: "30" } });
  assert.equal(makeWindow("sensor.available_percent").tone, "warning");
  card._hass = makeHass({ "sensor.available_percent": { state: "80" } });
  assert.equal(makeWindow("sensor.available_percent").tone, "good");
  card._hass = makeHass({
    "sensor.available_percent": { state: "unknown" },
    "sensor.used": { state: "unavailable" },
  });
  assert.equal(makeWindow("sensor.available_percent").tone, "unknown");

  const window = card._windowTemplate({
    label: "Window",
    value: 30,
    used: 70,
    tone: "warning",
    limitReached: true,
  });
  assert.match(window, /Limit reached/);
  assert.match(window, /70% used/);
  assert.match(
    card._windowTemplate({ label: "Empty", value: null, used: null }),
    /Usage unavailable/,
  );
  assert.match(
    card._windowTemplate({ label: "Reset", value: 100 }),
    /Reset unavailable/,
  );
});

test("relative time covers past, future and invalid timestamps", () => {
  const card = new AIUsageWindowsCard();
  const originalNow = Date.now;
  const now = Date.parse("2026-12-14T12:00:00Z");
  Date.now = () => now;
  try {
    assert.equal(card._relative("bad-date"), "bad-date");
    assert.equal(card._relative(new Date(now - 30_000).toISOString()), "just now");
    assert.equal(card._relative(new Date(now - 300_000).toISOString()), "5m ago");
    assert.equal(card._relative(new Date(now - 7_200_000).toISOString()), "2h ago");
    assert.equal(card._relative(new Date(now - 172_800_000).toISOString()), "2d ago");
    assert.equal(
      card._relative(new Date(now + 30_000).toISOString(), true),
      "in <1m",
    );
    assert.equal(card._relative(new Date(now + 300_000).toISOString(), true), "in 5m");
    assert.equal(card._relative(new Date(now + 7_200_000).toISOString(), true), "in 2h");
    assert.equal(card._relative(new Date(now + 172_800_000).toISOString(), true), "in 2d");
  } finally {
    Date.now = originalNow;
  }
});

test("visual editor configures entities and emits edits", () => {
  const editor = new AIUsageWindowsCardEditor();
  editor.setConfig({
    title: "Usage",
    account_entity: "sensor.account",
    windows: [{ label: "Weekly", used_entity: "sensor.used" }],
  });
  editor.hass = makeHass();
  const form = editor.shadowRoot.form;
  assert.match(form.html, /Card title/);
  assert.match(form.html, /Weekly/);
  assert.equal(form.accountPicker.value, "sensor.account");
  assert.deepEqual(form.accountPicker.includeDomains, ["sensor"]);
  assert.deepEqual(form.availabilityPicker.includeDomains, ["binary_sensor"]);
  assert.equal(form.windowPicker.value, "sensor.used");

  form.title.value = "Updated";
  form.title.emit("change");
  assert.equal(editor._config.title, "Updated");
  const card = new AIUsageWindowsCard();
  assert.equal(card._updatedAt(undefined, [{ updated: new Date().toISOString() }]),
    "just now");
  form.accountPicker.emit("value-changed", undefined, {
    value: "sensor.new-account",
  });
  assert.equal(editor._config.account_entity, "sensor.new-account");
  form.windowPicker.emit("value-changed", undefined, {
    value: "sensor.new-used",
  });
  assert.equal(editor._config.windows[0].used_entity, "sensor.new-used");
  form.label.value = "Daily";
  form.label.emit("change");
  assert.equal(editor._config.windows[0].label, "Daily");
  form.addButton.emit("click");
  assert.equal(editor._config.windows.length, 2);
  form.removeButton.emit("click", { dataset: { index: "0" } });
  assert.equal(editor._config.windows.length, 1);
  assert.equal(editor.lastEvent.type, "config-changed");

  editor._change("availability_entity", "binary_sensor.ready");
  assert.deepEqual(editor._pickerMarkup("Ready", "ready", 0, "binary_sensor"),
    '<div class="picker-field"><label>Ready</label><ha-entity-picker class="entity-picker window-picker" data-index="0" data-field="ready" data-domain="binary_sensor"></ha-entity-picker></div>');
  assert.equal(editor._value("missing", "Fallback"), "Fallback");
});
