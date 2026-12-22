// Unit tests for the pure helpers of the card: node --test tools/tests
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  CARD_DEFAULTS,
  HannounceCard,
  allSpeakers,
  CHIME_SPECS,
  STRINGS,
  cleanConfig,
  colorVar,
  escapeHtml,
  fileExtension,
  formatClock,
  formatPercent,
  formatSpeakerSummary,
  formatTargets,
  groupSpeakersByArea,
  isQuietActive,
  languageOf,
  numberLocale,
  pickMimeType,
  quickAreas,
  renderChimeSamples,
  t,
  targetsStoreKey,
} from "../../custom_components/hannounce/frontend/hannounce.js";

const hass = (language, number_format = "language") => ({ language, locale: { language, number_format } });

test("every string exists in every language", () => {
  const keys = Object.keys(STRINGS.en).sort();
  for (const [lang, table] of Object.entries(STRINGS)) {
    assert.deepEqual(Object.keys(table).sort(), keys, `keys of ${lang}`);
    for (const [key, value] of Object.entries(table)) {
      assert.ok(!/[\u2013\u2014]/.test(value), `${lang}.${key} has a long dash`);
      const placeholders = (s) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
      assert.deepEqual(placeholders(value), placeholders(STRINGS.en[key]), `placeholders of ${lang}.${key}`);
    }
  }
});

test("language follows the user, English otherwise", () => {
  assert.equal(languageOf(hass("it")), "it");
  assert.equal(languageOf(hass("de-DE")), "de");
  assert.equal(languageOf(hass("fr-FR")), "fr");
  assert.equal(languageOf(hass("es")), "es");
  assert.equal(languageOf(hass("nl")), "nl");
  assert.equal(languageOf(hass("ro-RO")), "ro");
  assert.equal(languageOf({ language: "it", locale: { language: "en" } }), "en");
  assert.equal(languageOf(hass("pt-BR")), "en");
  assert.equal(languageOf(undefined), "en");
  assert.equal(t(hass("it"), "sent", { targets: "Cucina" }), "Inviato a Cucina");
  assert.equal(t(hass("de"), "send"), "Senden");
  assert.equal(t(hass("fr"), "send"), "Envoyer");
  assert.equal(t(hass("es"), "send"), "Enviar");
  assert.equal(t(hass("nl"), "send"), "Verzend");
  assert.equal(t(hass("ro"), "send"), "Trimite");
  assert.equal(t(hass("pt"), "send"), "Send");
  assert.equal(t(hass("it"), "missing_key"), "missing_key");
});

test("numbers follow the number format, not the language", () => {
  assert.equal(numberLocale(hass("it", "comma_decimal")), "en-US");
  assert.equal(numberLocale(hass("en", "decimal_comma")), "de");
  assert.equal(numberLocale(hass("it", "system")), undefined);
  assert.equal(numberLocale(hass("it", "language")), "it");
  assert.equal(formatPercent(hass("it"), 70), "70%");
  assert.equal(formatPercent(hass("en"), 5), "5%");
  assert.match(formatPercent(hass("it", "space_comma"), 70), /^70\s%$/u);
});

test("clock is minutes and two digit seconds", () => {
  assert.equal(formatClock(hass("it"), 3.9), "0:03");
  assert.equal(formatClock(hass("en"), 65), "1:05");
  assert.equal(formatClock(hass("en"), -2), "0:00");
});

test("targets read as a list, then as a count", () => {
  assert.equal(formatTargets(hass("it"), ["Cucina"]), "Cucina");
  assert.equal(formatTargets(hass("it"), ["Cucina", "Salotto"]), "Cucina e Salotto");
  assert.equal(formatTargets(hass("en"), ["Kitchen", "Office", "Hall"]), "Kitchen, Office, and Hall");
  assert.equal(formatTargets(hass("it"), ["A", "B", "C", "D"]), "4 altoparlanti");
  assert.equal(formatTargets(hass("it"), []), "");
});

test("colors come from the theme palette", () => {
  assert.equal(colorVar(undefined), "var(--primary-color)");
  assert.equal(colorVar("deep-orange"), "var(--deep-orange-color)");
  assert.equal(colorVar("#4285f4"), "#4285f4");
  assert.equal(colorVar("rgb(1, 2, 3)"), "rgb(1, 2, 3)");
  assert.equal(colorVar("red;} :host{display:none"), "var(--primary-color)");
});

test("config keeps only what differs from the defaults", () => {
  assert.deepEqual(cleanConfig({ type: "custom:x", ...CARD_DEFAULTS, title: "", entities: [] }), { type: "custom:x" });
  assert.deepEqual(cleanConfig({ type: "custom:x", review: true, color: "red" }), { type: "custom:x", review: true, color: "red" });
});

test("helpers for recording and markup", () => {
  assert.equal(escapeHtml(`<b a="1">'&`), "&lt;b a=&quot;1&quot;&gt;&#39;&amp;");
  assert.equal(pickMimeType({ isTypeSupported: (type) => type === "audio/mp4" }), "audio/mp4");
  assert.equal(pickMimeType(undefined), "");
  assert.equal(fileExtension("audio/webm;codecs=opus"), "webm");
  assert.equal(fileExtension("audio/mp4"), "m4a");
  assert.equal(fileExtension("audio/x-unknown"), "audio");
});

test("chime preview synthesizes non-silent bounded samples", () => {
  assert.equal(renderChimeSamples("none", 8000), null);
  assert.equal(renderChimeSamples("unknown", 8000), null);
  for (const [name, spec] of Object.entries(CHIME_SPECS)) {
    const samples = renderChimeSamples(name, 8000);
    assert.ok(samples instanceof Float32Array, name);
    assert.equal(samples.length, Math.ceil(spec.duration * 8000), name);
    let peak = 0;
    for (const v of samples) {
      assert.ok(v >= -1 && v <= 1, `${name} sample out of bounds`);
      peak = Math.max(peak, Math.abs(v));
    }
    assert.ok(peak > 0.2, `${name} should be audible`);
  }
});

test("quiet hours evaluation handles schedules, overnight wrap, and entities", () => {
  const mkHass = (entityState = "off") => ({
    config: { time_zone: "UTC" },
    states: { "input_boolean.sleep": { state: entityState } },
  });
  const night = { enabled: true, start: "22:00", end: "07:00", entity_id: "input_boolean.sleep" };

  assert.equal(isQuietActive(mkHass("off"), { ...night, enabled: false }, new Date("2026-01-01T23:00:00Z")), false);
  assert.equal(isQuietActive(mkHass("off"), night, new Date("2026-01-01T22:00:00Z")), true);
  assert.equal(isQuietActive(mkHass("off"), night, new Date("2026-01-01T06:59:00Z")), true);
  assert.equal(isQuietActive(mkHass("off"), night, new Date("2026-01-01T07:00:00Z")), false);
  assert.equal(isQuietActive(mkHass("off"), night, new Date("2026-01-01T14:00:00Z")), false);
  assert.equal(isQuietActive(mkHass("on"), night, new Date("2026-01-01T14:00:00Z")), true);

  const nap = { enabled: true, start: "13:00", end: "15:00" };
  assert.equal(isQuietActive(mkHass(), nap, new Date("2026-01-01T13:30:00Z")), true);
  assert.equal(isQuietActive(mkHass(), nap, new Date("2026-01-01T15:00:00Z")), false);

  // Built-in manual quiet switch activates quiet mode even when schedule is disabled
  const manualOnly = { enabled: false, switch_entity_id: "switch.ha_nnounce_quiet_hours" };
  const hassWithSwitch = (swState) => ({
    config: { time_zone: "UTC" },
    states: { "switch.ha_nnounce_quiet_hours": { state: swState } },
  });
  assert.equal(isQuietActive(hassWithSwitch("off"), manualOnly, new Date("2026-01-01T14:00:00Z")), false);
  assert.equal(isQuietActive(hassWithSwitch("on"), manualOnly, new Date("2026-01-01T14:00:00Z")), true);
});

test("area grouping and quick area chips skip single-speaker and all-speaker areas", () => {
  const speakers = [
    { entity_id: "media_player.a", name: "Kitchen", area: "Living", area_id: "living", area_icon: "mdi:sofa" },
    { entity_id: "media_player.b", name: "Lounge", area: "Living", area_id: "living", area_icon: "mdi:sofa" },
    { entity_id: "media_player.c", name: "Bedroom", area: "Bedroom", area_id: "bed", area_icon: null },
    { entity_id: "media_player.d", name: "All House", area: null, area_id: null, area_icon: null },
  ];
  const { areas, ungrouped } = groupSpeakersByArea(speakers);
  assert.equal(areas.length, 2);
  assert.equal(areas[0].name, "Living");
  assert.equal(areas[0].icon, "mdi:sofa");
  assert.equal(areas[1].icon, "mdi:floor-plan");
  assert.equal(ungrouped.length, 1);

  const quick = quickAreas(speakers);
  assert.deepEqual(
    quick.map((a) => a.key),
    ["living"]
  );

  // If every speaker is in the same area, don't duplicate the All chip
  assert.deepEqual(quickAreas(speakers.slice(0, 2)), []);

  assert.equal(formatSpeakerSummary(hass("it"), []), "Scegli altoparlanti");
  assert.equal(formatSpeakerSummary(hass("en"), ["Kitchen", "Living"]), "Kitchen, Living");
  assert.equal(formatSpeakerSummary(hass("it"), ["Cucina", "Soggiorno", "Studio", "Camera"]), "Cucina, Soggiorno (+2)");
});

test("All never adds a group next to its own members", () => {
  const kitchen = { entity_id: "media_player.kitchen", group: false };
  const study = { entity_id: "media_player.study", group: false };
  const house = { entity_id: "media_player.whole_house", group: true };
  assert.deepEqual(allSpeakers([kitchen, house, study]), [kitchen, study]);
  // Only groups: All is those groups
  assert.deepEqual(allSpeakers([house]), [house]);
  assert.deepEqual(allSpeakers([]), []);
  assert.deepEqual(allSpeakers(undefined), []);
});

test("cards limited to some speakers keep their own selection", () => {
  assert.equal(targetsStoreKey({}), "");
  assert.equal(targetsStoreKey({ entities: [] }), "");
  assert.equal(targetsStoreKey(undefined), "");
  assert.equal(targetsStoreKey({ entities: ["media_player.a", "media_player.b"] }), "media_player.a,media_player.b");
  // Order and duplicates don't split the saved selection
  assert.equal(
    targetsStoreKey({ entities: ["media_player.b", "media_player.a", "media_player.b"] }),
    "media_player.a,media_player.b"
  );
});

test("quickAreas skips areas that only have one single speaker plus a group", () => {
  const speakers = [
    { entity_id: "media_player.kitchen", name: "Kitchen", area: "Living", area_id: "living", group: false },
    { entity_id: "media_player.living_grp", name: "Living Group", area: "Living", area_id: "living", group: true },
    { entity_id: "media_player.bedroom", name: "Bedroom", area: "Bedroom", area_id: "bed", group: false },
  ];
  assert.deepEqual(quickAreas(speakers), []);
});

test("errors from the upload, the WebSocket and the actions read in the user's language", () => {
  const shown = [];
  const card = { _hass: hass("it"), _toast: (text) => shown.push(text) };
  const show = (err) => HannounceCard.prototype._showError.call(card, err);
  show({ code: "alexa_disabled", message: "Alexa support is disabled." }); // upload and hannounce/say
  show({ code: "home_assistant_error", translation_key: "external_https_required", message: "Alexa speakers require..." }); // replay action
  show({ code: "home_assistant_error", translation_key: "quiet_hours", message: "Quiet hours..." });
  show({ code: "service_validation_error", translation_key: "no_message", message: "There is no recent message..." }); // expired replay
  show({ code: "home_assistant_error", message: "Something else" });
  assert.deepEqual(shown, [
    STRINGS.it.err_alexa_disabled,
    STRINGS.it.err_external_https,
    STRINGS.it.err_quiet_hours,
    STRINGS.it.err_no_message,
    t(hass("it"), "err_generic", { message: "Something else" }),
  ]);
});

/* A card without its DOM: the parts that draw only record that they were called. */
const bareCard = (fields) =>
  Object.assign(Object.create(HannounceCard.prototype), {
    _hass: hass("en"),
    _config: {},
    _prefs: {},
    isConnected: true,
    _render() {},
    _subscribe() {},
    ...fields,
  });

test("the card loads again by itself when the integration is not ready yet", async (context) => {
  context.mock.timers.enable({ apis: ["setTimeout"] });
  const info = { speakers: [], defaults: { volume: 60, set_volume: true, chime: "soft" } };
  let calls = 0;
  const card = bareCard();
  card._hass.callWS = async () => {
    calls += 1;
    if (calls < 3) throw { code: "not_set_up", message: "HA-nnounce is not set up" };
    return info;
  };
  const settle = async () => { for (let i = 0; i < 5; i++) await Promise.resolve(); };
  await card._load();
  assert.equal(card._loadError, "not_set_up");
  context.mock.timers.tick(3000);
  await settle();
  assert.equal(calls, 2);
  context.mock.timers.tick(3000); // the second wait is longer
  await settle();
  assert.equal(calls, 2);
  context.mock.timers.tick(3000);
  await settle();
  assert.equal(calls, 3);
  assert.equal(card._info, info);
  assert.equal(card._loadError, undefined);
  context.mock.timers.tick(120000);
  await settle();
  assert.equal(calls, 3);
});

test("a card that left the page doesn't keep loading", async (context) => {
  context.mock.timers.enable({ apis: ["setTimeout"] });
  let calls = 0;
  const card = bareCard({ isConnected: false });
  card._hass.callWS = async () => { calls += 1; throw { code: "not_set_up" }; };
  await card._load();
  context.mock.timers.tick(120000);
  assert.equal(calls, 1);
});

test("a recording that could not be sent stays on the card", async () => {
  const blob = new Blob(["voice"], { type: "audio/webm" });
  const run = async ({ response, targets = ["media_player.kitchen"], duration }) => {
    const states = [];
    const toasts = [];
    const card = bareCard({
      _targets: () => targets,
      _currentChime: () => "soft",
      _setRec: (state) => states.push(state),
      _toast: (text) => toasts.push(text),
      _el: { send: { focus() {} } },
    });
    card._hass.fetchWithAuth = async () => response();
    await card._send(blob, duration);
    if (card._pending) URL.revokeObjectURL(card._pending.url);
    return { state: states.at(-1), kept: card._pending?.blob === blob && card._pending.duration === duration, toasts };
  };
  const refused = (status, code) => () => ({ ok: false, status, json: async () => ({ code, message: code }) });

  const offline = await run({ duration: 4, response: () => { throw new TypeError("Failed to fetch"); } });
  assert.deepEqual([offline.state, offline.kept, offline.toasts.length], ["review", true, 1]);
  const quiet = await run({ duration: 4, response: refused(422, "quiet_hours") });
  assert.deepEqual([quiet.state, quiet.kept, quiet.toasts], ["review", true, [STRINGS.en.err_quiet_hours]]);
  const gone = await run({ duration: 4, targets: [] });
  assert.deepEqual([gone.state, gone.kept, gone.toasts], ["review", true, [STRINGS.en.err_unavailable]]);
  // The same recording would fail again
  const silent = await run({ duration: 4, response: refused(422, "no_voice") });
  assert.deepEqual([silent.state, silent.kept, silent.toasts], ["idle", false, [STRINGS.en.err_no_voice]]);
  // A file can be picked again
  const file = await run({ response: refused(400, "play_failed") });
  assert.deepEqual([file.state, file.kept], ["idle", false]);
});

test("a microphone that opens after a cancel is closed again", async () => {
  const opening = [];
  const states = [];
  const fakeStream = () => {
    const track = { stopped: false, stop() { this.stopped = true; } };
    return { track, getTracks: () => [track] };
  };
  const saved = Object.fromEntries(["navigator", "window", "MediaRecorder", "requestAnimationFrame"].map((key) => [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
  const define = (key, value) => Object.defineProperty(globalThis, key, { value, configurable: true, writable: true });
  define("navigator", { mediaDevices: { getUserMedia: () => new Promise((resolve) => opening.push(resolve)) } });
  define("window", { addEventListener() {}, removeEventListener() {} });
  define("MediaRecorder", class { mimeType = "audio/webm"; addEventListener() {} start() {} stop() {} });
  try {
    const card = bareCard({
      _rec: "idle",
      style: { setProperty() {} },
      _targets: () => ["media_player.kitchen"],
      _capturePath: () => "browser",
      _setRec(state) { this._rec = state; states.push(state); },
      _startTimer() {},
      _discard() {},
    });
    const first = card._begin();
    card._cancel();
    const second = card._begin();
    const [late, current] = [fakeStream(), fakeStream()];
    opening[1](current);
    await second;
    opening[0](late);
    await first;
    assert.equal(late.track.stopped, true);
    assert.equal(current.track.stopped, false);
    assert.equal(card._capture.stream, current);
    assert.deepEqual(states, ["preparing", "idle", "preparing", "recording"]);
    card._cancel();
    assert.equal(current.track.stopped, true);
  } finally {
    for (const [key, descriptor] of Object.entries(saved)) {
      if (descriptor) Object.defineProperty(globalThis, key, descriptor);
      else delete globalThis[key];
    }
  }
});

test("a long press opens the speaker once and doesn't eat the next tap", (context) => {
  context.mock.timers.enable({ apis: ["setTimeout"] });
  const opened = [];
  const card = bareCard({ _moreInfo: (id) => opened.push(id) });
  const listeners = {};
  card._wireLongPress({ addEventListener: (type, handler) => (listeners[type] = handler) }, ".badge");
  const fire = (type, { id = "media_player.kitchen", pointerType = "touch" } = {}) =>
    listeners[type]({ pointerType, preventDefault() {}, target: { closest: () => ({ dataset: { id } }) } });

  // Android sends contextmenu after our timer, and no click
  fire("pointerdown");
  context.mock.timers.tick(600);
  fire("contextmenu");
  fire("pointerup");
  assert.deepEqual(opened, ["media_player.kitchen"]);
  fire("pointerdown");
  fire("pointerup");
  assert.equal(card._endLongPress(), false, "the next tap selects the speaker");

  // Or before it, and the click that follows is part of the long press
  fire("pointerdown");
  context.mock.timers.tick(300);
  fire("contextmenu");
  context.mock.timers.tick(600);
  assert.equal(opened.length, 2);
  assert.equal(card._endLongPress(), true);

  // A right click opens it too, "All" has nothing to open
  fire("pointerdown", { pointerType: "mouse" });
  fire("contextmenu", { pointerType: "mouse" });
  fire("pointerdown", { id: "*" });
  context.mock.timers.tick(600);
  assert.equal(opened.length, 3);
});

test("replay uses the volume of the card, once per tap", async () => {
  const calls = [];
  const replay = async (volume) => {
    const card = bareCard({ _targets: () => ["media_player.kitchen"], _volumeValue: () => volume, _names: String, _success() {} });
    card._hass.callService = async (...args) => { calls.push(args); };
    await Promise.all([card._replay(), card._replay()]);
  };
  await replay("keep");
  await replay("40");
  assert.deepEqual(calls.map((args) => args[2]), [{ volume: "keep" }, { volume: 40 }]);
});
