// Einstellungsseite von Facade Conductor in der Seitenleiste.
// Ohne Build-Schritt: ein Web Component, Texte aus strings.json, Daten über die Websocket-Befehle in websocket.py.

// dieselbe Versionsnummer wie panel.js, sonst liefert der Browser nach einem Update alte Texte
const STRINGS = await fetch(new URL(`./strings.json${new URL(import.meta.url).search}`, import.meta.url))
  .then((r) => r.json())
  .catch(() => ({}));

const TABS = ["overview", "rooms", "settings"];
const SECTIONS = ["schedule", "daylight", "vacation", "windows", "heat", "weather", "safety", "leave", "messages", "voice", "behavior", "about"];
// die Rubriken in Gruppen, in derselben Reihenfolge wie SECTIONS
const SECTION_GROUPS = {
  day: ["schedule", "daylight", "vacation"],
  protect: ["windows", "heat", "weather", "safety"],
  away: ["leave", "messages", "voice"],
  system: ["behavior", "about"],
};
// Abschnitte der Raumseite
const ROOM_PARTS = ["overview", "covers", "window", "situations", "sun", "climate", "sleep", "more"];
// Strichsymbole für die Knöpfe einer Zeile in der Raumübersicht
const ICON_COPY = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/></svg>';
const ICON_TUNE = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/></svg>';
// gewählte Entitäten: Schlüssel, Text und wo man sie einstellt
const HOUSE_SOURCES = [
  ["weather", "weather_entity", "heat"],
  ["lux_sensor", "lux_sensor", "daylight"],
  ["outdoor_temp", "outdoor_temp", "weather"],
  ["outdoor_humidity", "outdoor_humidity", "weather"],
  ["rain_sensor", "rain_sensor", "weather"],
  ["wind_direction", "wind_direction", "weather"],
  ["wind_speed", "wind_speed", "weather"],
  ["wind_gust", "wind_gust", "weather"],
  ["speaker", "speaker_house", "messages"],
  ["alarm_panel", "alarm_panel", "messages"],
];
const ROOM_SOURCES = [
  ["window_sensor", "window_sensor", "window"],
  ["window_tilt_sensor", "window_tilt", "window"],
  ["cooling_sensor", "cooling_sensor", "climate"],
  ["humidity_sensor", "humidity_sensor", "climate"],
  ["wall_sensor", "wall_sensor", "climate"],
  ["sleep_sensor", "sleep_sensor", "sleep"],
  ["wake_sensor", "wake_sensor", "sleep"],
  ["speaker", "speaker_room", "more"],
];
// Zustand einer gewählten Entität. „unknown“ zählt nur bei Kontakten und Rollläden: eine Weckzeit
// ohne gestellten Wecker meldet zu Recht nichts
const sourceState = (id, state) =>
  !state ? "gone" : state.state === "unavailable" ? "down" : state.state === "unknown" && /^(binary_sensor|cover)\./.test(id) ? "unknown" : "ok";
const RANK = { ok: 0, missing: 1, unknown: 1, down: 2, gone: 2 };
const worst = (states) => states.reduce((a, b) => (RANK[b] > RANK[a] ? b : a), "ok");
const MOLD_RANK = { low: 0, medium: 1, high: 2 };
// Raum mit dem höchsten Schimmelrisiko, bei Gleichstand der feuchtere
const worstMold = (rooms) =>
  rooms
    .filter((r) => r.mold in MOLD_RANK)
    .sort((a, b) => MOLD_RANK[b.mold] - MOLD_RANK[a.mold] || (b.humidity_spot ?? 0) - (a.humidity_spot ?? 0))[0] ?? null;
// Tageslichtkurve: Zeit nach rechts, Helligkeit logarithmisch nach oben. Linear klebten 1500 und 3000 lx
// am Boden, sobald mittags 100 000 lx gemessen werden.
const DAY = { w: 720, h: 250, left: 40, right: 8, top: 56, bottom: 22 };
// d: Antwort von facade_conductor/daylight; o: Schwellen, Texte und Zeitformat
const daylightSvg = (d, o) => {
  // in der echten Breite zeichnen: verkleinert wäre die Schrift am Handy unlesbar
  const w = o.width || DAY.w;
  const start = d.now - d.keep;
  d = { ...d, points: d.points.filter((p) => p[0] >= start) }; // Älteres läge links neben der Achse
  const bottom = DAY.h - DAY.bottom;
  const r = (n) => Math.round(n * 10) / 10;
  const x = (t) => r(DAY.left + ((t - start) / d.keep) * (w - DAY.left - DAY.right));
  const top = 10 ** Math.ceil(Math.log10(Math.max(o.bright * 2, ...d.points.map((p) => p[1]))));
  const y = (v) => r(bottom - (Math.log10(Math.max(v, 1)) / Math.log10(top)) * (bottom - DAY.top));
  // fehlen mehr als drei Minuten, etwa bei einem Neustart, bleibt eine Lücke statt einer Geraden
  const line = (i) => d.points.map((p, k) => `${k && p[0] - d.points[k - 1][0] <= 180 ? "L" : "M"}${x(p[0])} ${y(p[i])}`).join("");
  const shade = d.events
    .map((e, k) => [Math.max(e[0], start), d.events[k + 1]?.[0] ?? d.now, e[1]])
    .filter(([from, to, phase]) => to > start && phase !== "day")
    .map(([from, to, phase]) => `<rect class="${phase}" x="${x(from)}" y="${DAY.top}" width="${r(x(to) - x(from))}" height="${bottom - DAY.top}"/>`);
  const grid = [];
  for (let v = 1; v <= top; v *= 10) {
    grid.push(`<line class="grid" x1="${DAY.left}" x2="${w - DAY.right}" y1="${y(v)}" y2="${y(v)}"/>`,
      `<text x="${DAY.left - 4}" y="${y(v) + 4}" text-anchor="end">${v >= 1000 ? `${v / 1000}k` : v}</text>`);
  }
  // shortcut: Striche zur vollen UTC-Stunde; in Zeitzonen mit halben Stunden steht dort etwa 05:30, reicht zur Orientierung
  for (let t = Math.ceil(start / 3600) * 3600; t < d.now; t += 3600) {
    if (o.hour(t) % 6 === 0) grid.push(`<text x="${x(t)}" y="${DAY.h - 6}" text-anchor="middle">${esc(o.time(t))}</text>`);
  }
  // Beschriftung in die erste von drei Reihen, in der sie keine andere überdeckt (Breite geschätzt). Wird es
  // zu eng, etwa am Handy, erst ohne Phase, dann nur mit Uhrzeit.
  const changes = d.events.filter((e) => e[0] >= start && e[2] !== "start");
  const texts = [
    (e) => `${o.time(e[0])} ${o.label[e[1]]} · ${o.pos[e[1]]} %`,
    (e) => `${o.time(e[0])} · ${o.pos[e[1]]} %`,
    (e) => o.time(e[0]),
  ];
  const layout = (text, force) => {
    const taken = [[], [], []];
    const placed = [];
    for (const e of changes) {
      const at = x(e[0]);
      const label = text(e);
      const span = label.length * 6 + 8;
      const left = at + span > w - DAY.right; // rechts kein Platz: nach links schreiben
      const [from, to] = left ? [at - span, at] : [at, at + span];
      let slot = taken.findIndex((row) => row.every(([a, b]) => to < a || from > b));
      if (slot < 0 && !force) return null;
      slot = slot < 0 ? 2 : slot;
      taken[slot].push([from, to]);
      placed.push({ e, at, label, left, row: 14 + slot * 13 });
    }
    return placed;
  };
  const marks = (layout(texts[0]) ?? layout(texts[1]) ?? layout(texts[2], true)).map(
    // der Strich beginnt unter den Beschriftungen, sonst kreuzt er die der Nachbarn
    ({ e, at, label, left, row }) => `<line class="mark ${e[2]}" x1="${at}" x2="${at}" y1="${DAY.top}" y2="${bottom}"/>
        <text class="label" x="${left ? at - 4 : at + 4}" y="${row}" text-anchor="${left ? "end" : "start"}">${esc(label)}</text>`,
  );
  const end = w - DAY.right;
  return `<svg class="daysvg" viewBox="0 0 ${w} ${DAY.h}" role="img" aria-label="${esc(o.title)}">
    ${shade.join("")}
    <rect class="band" x="${DAY.left}" y="${y(o.bright)}" width="${end - DAY.left}" height="${r(y(o.dark) - y(o.bright))}"/>
    ${grid.join("")}
    <line class="thr bright" x1="${DAY.left}" x2="${end}" y1="${y(o.bright)}" y2="${y(o.bright)}"/>
    <line class="thr dark" x1="${DAY.left}" x2="${end}" y1="${y(o.dark)}" y2="${y(o.dark)}"/>
    <text x="${end}" y="${y(o.bright) - 4}" text-anchor="end">${esc(o.brightText)}</text>
    <text x="${end}" y="${y(o.dark) + 12}" text-anchor="end">${esc(o.darkText)}</text>
    <path class="raw" d="${line(1)}"/>
    <path class="mean" d="${line(2)}"/>
    ${marks.join("")}
  </svg>`;
};
// Kurven im Panel und das Feld, in das sie gezeichnet werden
const LOGS = { daylight: "daychart", rain: "rainchart" };
// zusammenhängende Minuten, in denen hit gilt, als [von, bis]
const spansOf = (pts, hit) => {
  const out = [];
  for (const p of pts) {
    if (!hit(p)) continue;
    const last = out.at(-1);
    if (last && p[0] - last[1] < 30) last[1] = p[0] + 60;
    else out.push([p[0], p[0] + 60]);
  }
  return out;
};
// Regen- oder Windkurve: linear mit gestrichelter Schwelle, hinterlegt, solange ein Raum Regenschutz hatte.
// d: Antwort von facade_conductor/daylight mit log "rain", Punkte [Zeit, Regen, Wind, Räume mit Schutz]
const RAIN = { h: 130, left: 40, right: 8, top: 8, bottom: 20 };
const lineSvg = (d, o) => {
  const w = o.width || DAY.w;
  const start = d.now - d.keep;
  const pts = d.points.filter((p) => p[0] >= start);
  const bottom = RAIN.h - RAIN.bottom;
  const r = (n) => Math.round(n * 10) / 10;
  const x = (t) => r(RAIN.left + ((t - start) / d.keep) * (w - RAIN.left - RAIN.right));
  const top = Math.ceil(Math.max(o.floor, o.thr * 1.5, ...pts.map((p) => p[o.i] ?? 0)));
  const y = (v) => r(bottom - (v / top) * (bottom - RAIN.top));
  // fehlt ein Wert oder mehr als drei Minuten, bleibt eine Lücke
  const line = pts
    .map((p, k) => (p[o.i] == null ? "" : `${k && pts[k - 1][o.i] != null && p[0] - pts[k - 1][0] <= 180 ? "L" : "M"}${x(p[0])} ${y(p[o.i])}`))
    .join("");
  const shade = spansOf(pts, (p) => p[3]?.length).map(
    ([a, b]) => `<rect class="prot" x="${x(a)}" y="${RAIN.top}" width="${r(x(Math.min(b, d.now)) - x(a))}" height="${bottom - RAIN.top}"/>`,
  );
  const end = w - RAIN.right;
  const grid = [0, top].map((v) => `<line class="grid" x1="${RAIN.left}" x2="${end}" y1="${y(v)}" y2="${y(v)}"/>
    <text x="${RAIN.left - 4}" y="${y(v) + 4}" text-anchor="end">${v}</text>`);
  for (let t = Math.ceil(start / 3600) * 3600; t < d.now; t += 3600) {
    if (o.hour(t) % 6 === 0) grid.push(`<text x="${x(t)}" y="${RAIN.h - 5}" text-anchor="middle">${esc(o.time(t))}</text>`);
  }
  return `<svg class="daysvg rainsvg" viewBox="0 0 ${w} ${RAIN.h}" role="img" aria-label="${esc(o.title)}">
    ${shade.join("")}${grid.join("")}
    <line class="thr ${o.cls}" x1="${RAIN.left}" x2="${end}" y1="${y(o.thr)}" y2="${y(o.thr)}"/>
    <text x="${end}" y="${y(o.thr) - 4}" text-anchor="end">${esc(o.thrText)}</text>
    <path class="${o.cls}" d="${line}"/>
  </svg>`;
};
const GROUPS = ["house", "floor", "room"];
const EVENTS = ["unreachable", "manual", "safety", "rain", "window", "alarm", "climate"];
const MODES = ["off", "dry_run", "auto"];
const DIRECTIONS = ["none", "n", "ne", "e", "se", "s", "sw", "w", "nw"];
const POSITIONS = ["day", "gloomy", "dusk", "night", "tilted", "open", "shade", "rain"];
const WINDOW_CLASSES = ["window", "door", "opening", "garage_door"];
// davon Türen: Aussperrschutz ist dort vorgewählt
const DOOR_CLASSES = ["door", "garage_door"];
const REASON_COLOR = {
  schedule: "var(--info-color, #039be5)",
  evening_cooling: "var(--info-color, #039be5)",
  heat_protection: "var(--warning-color, #ffa600)",
  window_tilted: "var(--success-color, #43a047)",
  window_open: "var(--success-color, #43a047)",
  sleep: "var(--secondary-text-color)",
  manual: "var(--primary-text-color)",
  lockout_protection: "var(--success-color, #43a047)",
  safety: "var(--error-color, #db4437)",
  frost: "var(--info-color, #039be5)",
  rain_protection: "var(--info-color, #039be5)",
  wind_protection: "var(--warning-color, #ffa600)",
  vacation: "var(--info-color, #039be5)",
};

const pct = (v) => (v == null ? "–" : `${v} %`);
// Eigenes Zeitfeld: type="time" zeigt je nach Sprache des Browsers AM/PM, gemeint sind aber 24 Stunden
const TIME_FIELD = 'type="text" inputmode="numeric" maxlength="5" placeholder="hh:mm" class="time" data-time';
// „7“, „730“, „7:30“ und „07:30“ werden zu „07:30“, alles andere ist ungültig
const parseTime = (text) => {
  const m = text.trim().match(/^(\d{1,2}):?(\d{2})?$/);
  if (!m || Number(m[1]) > 23 || Number(m[2] ?? 0) > 59) return undefined;
  return `${m[1].padStart(2, "0")}:${m[2] ?? "00"}`;
};
// Jedes Suchwort muss im Text vorkommen, Reihenfolge egal: „küche fenster“ findet „Fenster Küche“
const matches = (query, text) =>
  query.toLowerCase().split(/\s+/).filter(Boolean).every((word) => text.includes(word));
// Vorschlag für die Zustände einer gewählten Entität
const suggestStates = (id) =>
  id.startsWith("media_player.") ? "on, playing, paused" : id.startsWith("alarm_control_panel.") ? "triggered" : "on";
// Himmelsrichtung der Oberkante des Handys: iPhone liefert sie direkt, Android nur im absoluten Ereignis,
// dort zählt alpha gegen den Uhrzeigersinn
const heading = (e) => e.webkitCompassHeading ?? (e.absolute && e.alpha != null ? (360 - e.alpha) % 360 : null);
// gleiche Wörter in beliebiger Reihenfolge, ohne Umlaute und doppelte Buchstaben: „Rolladen - Erdgeschoss“
// und „Rollläden Erdgeschoss“ klingen für Assist gleich
const words = (s) =>
  s
    .toLowerCase()
    .replace(/ä/g, "a")
    .replace(/ö/g, "o")
    .replace(/ü/g, "u")
    .replace(/ß/g, "s")
    .split(/[^a-z0-9]+/)
    .filter(Boolean)
    .map((w) => w.replace(/(.)\1+/g, "$1"))
    .sort()
    .join(" ");
const sameName = (a, b) => words(a) === words(b);
// leeres Feld heißt „kein Wert“
const num = (v) => (v === undefined || v === "" ? null : Number(v));
// Zahl außerhalb von min und max eines Feldes (leere Grenze heißt offen) oder gar keine Zahl
const outOfRange = (value, min, max) => {
  const n = Number(value);
  return !Number.isFinite(n) || (min !== "" && n < Number(min)) || (max !== "" && n > Number(max));
};
const splitList = (text) => (text || "").split(",").map((x) => x.trim()).filter(Boolean);
const COLLATOR = new Intl.Collator(undefined, { sensitivity: "base" });
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class FacadeConductorPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    // Gerüst einmal anlegen: die Meldebereiche bleiben beim Neuzeichnen stehen, nur ihr Text wechselt.
    // Ein Live-Bereich, der samt Inhalt neu entsteht, wird von Bildschirmlesern oft nicht angesagt.
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><div id="app"></div>
      <div class="toast" role="status"></div><div class="errbar" role="alert"></div><div class="sr" role="alert"></div>`;
    this._app = this.shadowRoot.getElementById("app");
    // Fehler am Feld: Selektor → { text, value }, bis das Feld geglückt gespeichert, korrigiert oder der Raum verlassen ist
    this._errors = new Map();
    // wer tippt, wird nicht neu gezeichnet, bis das Feld übernommen oder verlassen ist
    this._typing = false;
    this.shadowRoot.addEventListener("input", (e) => {
      if (e.target.matches?.("input:not([type=checkbox]):not(.combo-input)")) this._typing = true;
      // wer korrigiert, braucht den alten Hinweis nicht mehr; geprüft wird beim Übernehmen erneut
      const sel = this._selector(e.target);
      if (sel && this._errors.delete(sel)) this._showErrors();
    });
    for (const type of ["change", "focusout"]) this.shadowRoot.addEventListener(type, () => (this._typing = false));
    this._watch = [];
    this._loadedAt = 0;
    this._tab = "overview";
    this._room = null;
    this._info = null;
    this._key = null;
    this._open = new Set();
    this._combos = {};
    this._coverFilter = "";
    this._draft = {};
    this._help = false;
    this._section = SECTIONS[0];
    this._part = ROOM_PARTS[0];
    this._allSources = false;
    // breit: Einstellungen mit Leiste links, schmal: zum Aufklappen
    this._wide = matchMedia("(min-width: 900px)");
    this._wide.addEventListener("change", () => this._info && !this._typing && this._render());
    // Home Assistant setzt hass und panel teils schon, bevor das Element definiert ist (strings.json lädt
    // noch). Dann liegen sie als eigene Felder vor den Settern und das Panel bliebe leer.
    for (const prop of ["panel", "narrow", "hass"]) {
      if (Object.hasOwn(this, prop)) {
        const value = this[prop];
        delete this[prop];
        this[prop] = value;
      }
    }
  }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    if (this._menu) this._menu.hass = hass;
    if (!old) return void this._load();
    if (this._timer || !this.isConnected || document.hidden) return;
    // hass wechselt bei jeder Zustandsänderung im Haus: nachladen nur, wenn sich etwas Angezeigtes ändert,
    // sonst spätestens alle 30 s, und höchstens alle 2 s
    const changed = this._watch.some((id) => hass.states[id] !== old.states[id]);
    if (changed || Date.now() - this._loadedAt > 30000)
      this._timer = setTimeout(() => ((this._timer = null), this._load()), 2000);
  }

  connectedCallback() {
    if (this._hass) this._load();
  }

  disconnectedCallback() {
    clearTimeout(this._timer);
    Object.values(this._logs || {}).forEach((l) => clearTimeout(l.timer));
    this._timer = null;
    this._compassStop();
  }

  set panel(value) {
    this._version = value?.config?.version;
  }

  set narrow(value) {
    this._narrow = value;
    if (this._menu) this._menu.narrow = value;
  }

  _t(key, vars = {}) {
    const lang = (this._hass?.locale?.language || this._hass?.language || "en").startsWith("de") ? "de" : "en";
    const text = STRINGS[lang]?.[key] ?? STRINGS.en?.[key] ?? key;
    return text.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? `{${k}}`);
  }

  // Lange Erklärung hinter einem „?“: klappt beim Antippen auf und bleibt über das Neuzeichnen offen.
  // Kurze Warnungen, die gerade gelten (class="hint"), bleiben sichtbar.
  _hint(key) {
    const id = `hint-${key}`;
    return `<details class="qhelp" data-section="${id}" ${this._open.has(id) ? "open" : ""}>
      <summary><span class="q" aria-hidden="true">?</span>${esc(this._t("explain"))}</summary>
      <p class="muted">${esc(this._t(key))}</p>
    </details>`;
  }

  _name(entityId) {
    return this._hass.states[entityId]?.attributes.friendly_name || entityId;
  }

  _stateText(entityId) {
    const state = this._hass.states[entityId];
    return state ? this._hass.formatEntityState(state) : "";
  }

  _area(entityId) {
    const entity = this._hass.entities?.[entityId];
    return entity?.area_id || this._hass.devices?.[entity?.device_id]?.area_id || null;
  }

  async _load() {
    // nicht neu zeichnen, während jemand tippt oder eine Suchliste offen ist; der nächste Takt holt es nach
    if (this._typing || this.shadowRoot.activeElement?.matches('.combo-input[aria-expanded="true"]')) return;
    this._loadedAt = Date.now();
    let info = null;
    let error = null;
    try {
      info = await this._hass.callWS({ type: "facade_conductor/info" });
    } catch (err) {
      error = err.message || err.code || String(err);
      // etwa während des Neuladens nach dem Speichern: einmal kurz danach erneut fragen
      if (!this._error) this._reloadSoon();
    }
    // nur neu zeichnen, wenn sich etwas Sichtbares geändert hat, sonst springt der Cursor
    const windows = (info?.rooms || []).map((r) => this._stateText(r.data.window_sensor)).join("|");
    // Zustände der Quellen und wer zu Hause ist: die zeigt die Übersicht
    const states = info
      ? [
          ...[...this._sources(info).map((s) => s.id), ...info.persons.map((p) => p.id)].map((id) => this._hass.states[id]?.state),
          this._hass.states[info.house.weather]?.attributes.temperature,
        ]
      : [];
    const key = JSON.stringify([info, error, windows, states]);
    this._watch = info
      ? [info.mode_entity, info.vacation_entity, ...info.rooms.flatMap((r) => [r.reason_entity, r.manual_entity, r.data.window_sensor, ...(r.data.covers || [])])].filter(Boolean)
      : [];
    if (key === this._key) return;
    this._key = key;
    this._info = info;
    this._error = error;
    this._render();
  }

  _reloadSoon() {
    // Speichern lädt die Integration neu, das dauert einen Moment
    setTimeout(() => this._load(), 1500);
  }

  // field: Selektor des auslösenden Feldes; ein Fehler steht dann dort statt oben
  async _call(message, toast = this._t("saved"), field = null) {
    // wer während der Anfrage Raum oder Ansicht wechselt, hat dort ein gleichnamiges, aber fremdes Feld
    const view = this._view;
    const here = () => field && view === this._view;
    try {
      const result = await this._hass.callWS(message);
      if (here()) this._errors.delete(field);
      this._flash(toast);
      // die vorab geänderte Anzeige (neue Zeile, entfernter Eintrag) gleich zeigen; Fokus und Scrollstand bleiben
      if (!this._typing) this._render();
      this._reloadSoon();
      return result ?? true; // Befehle ohne Rückgabe gelten auch als geglückt
    } catch (err) {
      const text = this._t("error", { msg: err.message || err.code });
      const el = here() && this.shadowRoot.querySelector(field);
      if (el) {
        // die Eingabe bleibt im Feld, damit man sie korrigieren kann
        this._errors.set(field, { text, value: el.classList.contains("combo-input") ? undefined : el.value });
        this._showErrors();
        this._announce(el, text);
      } else this._fail(text);
      // die Anzeige wurde schon vorab geändert; den echten Stand neu holen
      this._key = null;
      this._load();
      return null;
    }
  }

  // Erfolg: kurz unten. Der Bereich bleibt stehen, nur der Text wechselt.
  _flash(text) {
    const toast = this.shadowRoot.querySelector(".toast");
    toast.textContent = text;
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => (toast.textContent = ""), 2500);
  }

  // Fehler ohne eigenes Feld: bleibt stehen, bis er geschlossen wird
  _fail(text) {
    const root = this.shadowRoot;
    const bar = root.querySelector(".errbar");
    const active = root.activeElement;
    const inBar = active && bar.contains(active);
    // Rücksprung merken; steht man schon in der Leiste, gilt der vom ersten Fehler
    if (!inBar) this._failBack = active && this._selector(active);
    bar.innerHTML = `<span>${esc(text)}</span><button class="icon" aria-label="${esc(this._t("close"))}">×</button>`;
    const close = bar.querySelector("button");
    close.addEventListener("click", () => {
      bar.textContent = "";
      // der Knopf verschwindet: Fokus zurück, wo man war, sonst an den gewählten Reiter, nicht an den Seitenanfang
      const back = this._failBack;
      const target = (back && root.querySelector(back)) || root.querySelector('[role=tab][aria-selected="true"]');
      if (target) this._calm(target);
    });
    // der alte Knopf ist ersetzt: der Fokus bleibt in der Leiste
    if (inBar) close.focus();
  }

  // Feldfehler zusätzlich ansagen: aria-describedby wird erst vorgelesen, wenn das Feld den Fokus hat
  _announce(el, text) {
    // Felder im Satz tragen ihren Namen als aria-label, die übrigen als Text vorn im label
    const name = el.getAttribute("aria-label") || el.closest("label")?.firstChild?.textContent.trim();
    // mehrere Fehler in einem Zug (Entwurf, Feldgruppe) als eine Ansage, sonst bleibt nur die letzte
    if (!this._said) {
      const sr = this.shadowRoot.querySelector(".sr");
      this._said = [];
      // leeren und kurz danach setzen, sonst wird derselbe Text kein zweites Mal angesagt
      sr.textContent = "";
      setTimeout(() => ((sr.textContent = this._said.join(" ")), (this._said = null)), 50);
    }
    this._said.push(name ? `${name}: ${text}` : text);
  }

  // Fehler am Feld zeigen: Text darunter, aria-invalid, der falsche Wert bleibt stehen.
  // Fehlt das Feld (Ansicht verlassen), ist die Eingabe verworfen.
  _showErrors() {
    const root = this.shadowRoot;
    root.querySelectorAll(".ferr").forEach((e) => e.remove());
    root.querySelectorAll("[aria-invalid]").forEach((e) => (e.removeAttribute("aria-invalid"), e.removeAttribute("aria-describedby")));
    let n = 0;
    for (const [sel, { text, value }] of this._errors) {
      const el = root.querySelector(sel);
      if (!el) {
        this._errors.delete(sel);
        continue;
      }
      if (value !== undefined) el.value = value;
      const id = `ferr-${n++}`;
      el.setAttribute("aria-invalid", "true");
      el.setAttribute("aria-describedby", id);
      // aria-hidden: gehört nicht in den Namen des Feldes, sondern wird über aria-describedby vorgelesen
      const msg = Object.assign(document.createElement("span"), { id, className: "ferr", textContent: text });
      msg.setAttribute("aria-hidden", "true");
      (el.closest("label, .prow") || el.parentElement).append(msg);
    }
  }

  // Prüfen vor dem Senden: Text des Fehlers oder null. old ist der bisherige Wert für Pflichtfelder.
  _check(el, allowEmpty, old) {
    const fmt = (v) => Number(v).toLocaleString(this._hass?.locale?.language);
    const range = () => this._t("err_range", { min: fmt(el.min), max: fmt(el.max) });
    if (el.validity?.badInput) return range();
    if (el.value.trim() === "") return allowEmpty ? null : this._t("err_required", { old: old ?? "–" });
    if (el.dataset.time !== undefined) return parseTime(el.value) ? null : this._t("time_invalid", { value: el.value.trim() });
    return outOfRange(el.value, el.min, el.max) ? range() : null;
  }

  // Fokus setzen, ohne dass ein Suchfeld seine Liste öffnet
  _calm(el) {
    this._calmFocus = true;
    el.focus();
    this._calmFocus = false;
  }

  // Zeichnen

  _render() {
    const root = this.shadowRoot;
    const active = root.activeElement;
    const focused = active && this._selector(active);
    // Scrollstand der Listen (Rollläden, Kontakte) über das Neuzeichnen halten, solange die Ansicht gleich bleibt
    const view = `${this._tab}|${this._section}|${this._room}|${this._part}`;
    const scrolls = view === this._view ? [...root.querySelectorAll(".checks")].map((c) => c.scrollTop) : [];
    this._view = view;
    this._all = Object.keys(this._hass.states);
    this._combos = {};
    const info = this._info;
    const body = this._error
      ? `<div class="card">${esc(this._error)}</div>`
      : !info
        ? ""
        : this[`_${this._tab}`](info);
    this._app.innerHTML = `
      <div class="toolbar">
        <ha-menu-button></ha-menu-button>
        <div class="title">Facade Conductor</div>
        ${info ? `<div class="modebar">${this._modes(info)}<button class="help" data-help aria-expanded="${this._help}" aria-controls="mode-help" aria-label="${esc(this._t("mode_help"))}">?</button></div>` : ""}
      </div>
      ${this._help ? this._modeHelp() : ""}
      <div class="tabs" role="tablist">
        ${TABS.map(
            (tab) =>
              `<button role="tab" data-tab="${tab}" aria-selected="${this._tab === tab}">${esc(this._t(`tab_${tab}`))}</button>`,
          )
          .join("")}
      </div>
      <div class="content">${body}</div>`;
    this._menu = root.querySelector("ha-menu-button");
    this._menu.hass = this._hass;
    this._menu.narrow = this._narrow;
    root.querySelectorAll(".checks").forEach((c, i) => scrolls[i] && (c.scrollTop = scrolls[i]));
    this._showErrors();
    // Fokus zurück an dieselbe Stelle; ist sie weg (Zeile entfernt), an die vorgemerkte Ersatzstelle
    const target = (focused && root.querySelector(focused)) || (this._fallback && root.querySelector(this._fallback));
    this._fallback = null;
    if (target) this._calm(target);
    this._bind();
  }

  // Wiederfinden eines Elements nach dem Neuzeichnen: über die id, sonst über seine data-Merkmale und den Wert
  _selector(el) {
    if (el.id) return `#${CSS.escape(el.id)}`;
    const names = el.getAttributeNames().filter((n) => n.startsWith("data-") || (n === "value" && el.type === "checkbox"));
    if (!names.length) return null;
    return el.tagName.toLowerCase() + names.map((n) => `[${n}="${CSS.escape(el.getAttribute(n))}"]`).join("");
  }

  async _service(domain, service, data, delay) {
    try {
      await this._hass.callService(domain, service, data);
    } catch (err) {
      this._fail(this._t("error", { msg: err.message || err.code }));
    }
    setTimeout(() => this._load(), delay);
  }

  _modes(info) {
    return `<div class="seg" role="radiogroup" aria-label="${esc(this._t("mode"))}">
      ${MODES.map(
        (m) =>
          `<button role="radio" data-mode="${m}" aria-checked="${info.mode === m}"><span class="dot ${m}"></span>${esc(this._t(`mode_${m}`))}</button>`,
      ).join("")}
    </div>`;
  }

  _modeHelp() {
    return `<div class="helpbox" id="mode-help">${MODES.map(
      (m) => `<p><b>${esc(this._t(`mode_${m}`))}:</b> ${esc(this._t(`mode_${m}_text`))}</p>`,
    ).join("")}</div>`;
  }

  _reasonText(room) {
    if (room.reason === "situation" && room.situation) return `${this._t("situation")}: ${this._name(room.situation)}`;
    const state = this._hass.states[room.reason_entity];
    if (state && state.state === room.reason) return this._hass.formatEntityState(state);
    return this._hass.localize(`component.facade_conductor.entity.sensor.reason.state.${room.reason}`) || room.reason;
  }

  _houseInput(key, attrs) {
    const value = this._info.house[key] ?? "";
    return `<input id="h-${key}" data-house="${key}" ${attrs} value="${esc(attrs.includes("data-time") ? String(value).slice(0, 5) : value)}">`;
  }

  _housePos(key) {
    const p = this._info.positions;
    return `<input id="hp-${key}" class="pct" type="number" min="0" max="100" step="1" data-hpos="${key}"
      aria-label="${esc(this._t(`pos_${key}`))}" value="${esc(p[key])}"${p[key] == null ? ` placeholder="${esc(p.dusk)}"` : ""}>`;
  }

  // Zeile mit Name und Erklärung links, Uhrzeit und Position rechts; so stehen die Felder untereinander
  _posRow(key, note, time = "") {
    return `<div class="prow"><label for="hp-${key}">${esc(this._t(`pos_${key}`))}<span class="cstate">${esc(this._t(note))}</span></label>
      ${time}<span class="pos">${this._housePos(key)} %</span></div>`;
  }

  // Einstellungen des Hauses in Gruppen. Breit: Leiste links, rechts eine Rubrik; schmal: zum Aufklappen.
  // Der Punkt zeigt den Zustand: Quellen erreichbar, eine fehlt, oder die Rubrik ist aus.
  _settings(info) {
    // fehlende Quellen zählen mit: ohne Außentemperatur ist Wetter nicht „aus“, sondern unvollständig
    const sources = [...this._missing(info), ...this._sources(info)];
    const offText = [this._t("off"), this._t("no_triggers"), this._t("sum_heat_off")];
    const sec = Object.fromEntries(
      SECTIONS.map((id) => {
        const [summary, body] = this[`_sec_${id}`](info);
        const mine = sources.filter((s) => s.go.section === id).map((s) => s.state);
        const state = mine.length ? worst(mine) : offText.includes(summary) ? "off" : null;
        return [id, { summary, body, dot: state ? this._sdot(state) : `<span class="sdot"></span>` }];
      }),
    );
    const groups = Object.entries(SECTION_GROUPS);
    if (this._wide.matches) {
      const id = this._section;
      const nav = groups
        .map(
          ([g, ids]) => `<div class="nhead">${esc(this._t(`grp_${g}`))}</div>
            ${ids.map((s) => `<button class="room sub" data-sec="${s}" aria-current="${s === id}"><span>${sec[s].dot}${esc(this._t(`sec_${s}`))}</span></button>`).join("")}`,
        )
        .join("");
      return `<div class="split">
        <nav class="card list" aria-label="${esc(this._t("tab_settings"))}">${nav}</nav>
        <div class="card">
          <div class="row"><h2>${esc(this._t(`sec_${id}`))}</h2><span class="muted">${esc(sec[id].summary)}</span></div>
          ${sec[id].body}
        </div>
      </div>`;
    }
    return groups
      .map(
        ([g, ids]) => `<h3 class="grp-h">${esc(this._t(`grp_${g}`))}</h3>
          ${ids
            .map(
              (id) => `<details class="section" data-section="${id}" ${this._open.has(id) ? "open" : ""}>
                <summary><span class="s-title">${sec[id].dot}${esc(this._t(`sec_${id}`))}</span><span class="s-sum">${esc(sec[id].summary)}</span></summary>
                <div class="s-body">${sec[id].body}</div>
              </details>`,
            )
            .join("")}`,
      )
      .join("");
  }

  _sec_schedule(info) {
    const h = info.house;
    const p = info.positions;
    const time = (key) => this._houseInput(key, `${TIME_FIELD} aria-label="${esc(this._t(key))}"`);
    return [
      this._t("sum_schedule", {
        end: String(h.night_end).slice(0, 5), day: p.day, dusk: p.dusk, start: String(h.night_start).slice(0, 5), night: p.night,
      }),
      `<div>${this._posRow("day", "schedule_morning", time("night_end"))}
       ${this._posRow("gloomy", "schedule_gloomy")}
       ${this._posRow("dusk", "schedule_evening")}
       ${this._posRow("night", "schedule_night", time("night_start"))}</div>
       ${this._hint("schedule_hint")}`,
    ];
  }

  _sec_windows(info) {
    const rows = info.rooms
      .filter((r) => r.data.window_sensor)
      .map(
        (r) =>
          `<div class="row"><span>${esc(r.name)} · ${esc(this._name(r.data.window_sensor))}</span>
          <span class="muted">${esc(this._stateText(r.data.window_sensor))}${
            // nur ein einfacher Kontakt braucht die Regel; Griff oder Kippsensor melden gekippt selbst
            r.data.window_sensor.startsWith("binary_sensor.") && !r.data.window_tilt_sensor
              ? ` · ${esc(this._t("counts_as", { m: this._t(`means_${r.data.window_means || "tilted"}`) }))}`
              : ""
          }</span></div>`,
      )
      .join("");
    return [
      this._t("sum_windows", { tilted: info.positions.tilted, open: info.positions.open }),
      `<div>${this._posRow("tilted", "windows_tilted")}
       ${this._posRow("open", "windows_open")}</div>
       ${this._hint("windows_open_hint")}
       <h3>${esc(this._t("windows_list"))}</h3>
       ${rows || `<p class="muted">${esc(this._t("no_contact"))}</p>`}
       ${this._hint("windows_room_hint")}`,
    ];
  }

  _sec_leave(info) {
    const h = info.house;
    const chosen = new Set(h.leave_contacts || []);
    const excluded = new Set(h.leave_exclude_persons || []);
    // ohne Bereich sind es oft keine Türen oder Fenster, etwa der Öffnungsstatus einer Tankstelle;
    // die zeigt erst der Schalter, gewählte Kontakte bleiben immer sichtbar
    const noArea = this._all.filter((id) => this._isContact(id) && !this._area(id) && !chosen.has(id)).length;
    const contacts = [
      ...new Set([
        ...this._all.filter((id) => this._isContact(id) && (this._allContacts || this._area(id))),
        ...chosen,
      ]),
    ]
      .sort((a, b) => this._name(a).localeCompare(this._name(b)));
    const isDoor = (id) => ["door", "garage_door"].includes(this._hass.states[id]?.attributes.device_class);
    const household = info.persons.filter((person) => !excluded.has(person.id)).length;
    return [
      h.leave_enabled ? this._t("sum_leave", { contacts: chosen.size, persons: household }) : this._t("off"),
      `<label class="switch"><input type="checkbox" id="l-enabled" ${h.leave_enabled ? "checked" : ""}> ${esc(this._t("leave_enabled"))}</label>
       ${this._hint("leave_hint")}
       <h3>${esc(this._t("leave_contacts"))}</h3>
       ${this._hint("leave_contacts_hint")}
       <div class="checks open">
         ${contacts
           .map(
             (id) => `<label><input type="checkbox" data-leave-contact value="${esc(id)}" ${chosen.has(id) ? "checked" : ""}>
               <span>${esc(this._name(id))}<span class="cstate">${esc(this._t(isDoor(id) ? "door" : "window"))} · ${esc(this._stateText(id))}</span></span></label>`,
           )
           .join("") || `<p class="muted">${esc(this._t("no_contact"))}</p>`}
       </div>
       ${noArea ? `<label class="switch"><input type="checkbox" data-all-contacts ${this._allContacts ? "checked" : ""}> ${esc(this._t("contacts_all", { n: noArea }))}</label>` : ""}
       <h3>${esc(this._t("leave_persons"))}</h3>
       <div class="checks open">${info.persons
         .map(
           (person) => `<div class="person">
             <label><input type="checkbox" data-leave-person value="${esc(person.id)}" ${excluded.has(person.id) ? "" : "checked"}>
               <span>${esc(this._name(person.id))}<span class="cstate">${esc(person.phones.length ? person.phones.map((x) => x.replace("mobile_app_", "")).join(", ") : this._t("no_phone"))}</span></span></label>
             ${person.phones.length ? `<button class="btn2" data-leave-test="${esc(person.id)}">${esc(this._t("send_test"))}</button>` : ""}
           </div>`,
         )
         .join("")}</div>`,
    ];
  }

  _sec_safety(info) {
    const triggers = info.house.safety || [];
    const pos = (v) => (v == null ? this._t("nothing") : `${v} %`);
    return [
      triggers.length ? this._t("sum_safety", { n: triggers.length }) : this._t("no_triggers"),
      `${this._hint("safety_hint")}
       ${triggers
         .map(
           (t, i) => `<div class="row">
             <span>${esc(this._t("safety_row", { name: this._name(t.entity), states: t.states.join(", "), home: pos(t.home), away: pos(t.away) }))}
               ${this._stateLine(t.entity)}</span>
             <button class="btn2" data-safety-del="${i}">${esc(this._t("remove"))}</button>
           </div>`,
         )
         .join("")}
       <div class="positions bottom">
         <label class="field">${esc(this._t("situation_entity"))}
           ${this._combo("x-entity", "draft", "safety", this._all, this._draft.safety)}</label>
         <label class="field">${esc(this._t("situation_states"))}
           <input id="x-states" class="filter" value="${esc(this._draft.xstates || "")}" placeholder="on"></label>
         <label class="field">${esc(this._t("safety_home"))}
           <input id="x-home" type="number" min="0" max="100" step="1" value="${esc(this._draft.home ?? "")}" placeholder="${esc(this._t("nothing"))}"></label>
         <label class="field">${esc(this._t("safety_away"))}
           <input id="x-away" type="number" min="0" max="100" step="1" value="${esc(this._draft.away ?? "")}" placeholder="${esc(this._t("nothing"))}"></label>
       </div>
       <div><button class="btn" data-action="safety-add">${esc(this._t("add_trigger"))}</button></div>`,
    ];
  }

  _sec_messages(info) {
    const h = info.house;
    const events = EVENTS;
    const on = events.filter((e) => h[`notify_${e}`] || h[`announce_${e}`]).map((e) => this._t(`msg_${e}`));
    const speakers = this._all.filter((id) => id.startsWith("notify."));
    return [
      on.length ? on.join(" · ") : this._t("off"),
      `${events
        .map(
          (e) => `<div class="row"><span>${esc(this._t(`msg_${e}_long`))}</span><span class="row start">
            <label class="switch"><input type="checkbox" data-notify="notify_${e}" ${h[`notify_${e}`] ? "checked" : ""}> ${esc(this._t("push"))}</label>
            <label class="switch"><input type="checkbox" data-notify="announce_${e}" ${h[`announce_${e}`] ? "checked" : ""}> ${esc(this._t("announce"))}</label>
          </span></div>`,
        )
        .join("")}
       <label class="field">${esc(this._t("speaker_house"))}
         ${this._combo("h-speaker", "house", "speaker", speakers, h.speaker)}</label>
       <div class="positions">
         <label class="field">${esc(this._t("alarm_panel"))}
           ${this._combo("h-alarm_panel", "house", "alarm_panel", this._all.filter((id) => id.startsWith("alarm_control_panel.")), h.alarm_panel)}</label>
         <label class="field">${esc(this._t("cold_below"))} ${this._houseInput("cold_below", 'type="number" min="0" max="25" step="1"')}</label>
       </div>
       ${this._hint("messages_hint")}`,
    ];
  }

  _sec_voice(info) {
    const levels = new Set(info.house.groups || []);
    const on = GROUPS.filter((g) => levels.has(g)).map((g) => this._t(`group_${g}`));
    // Gruppen, die es in Home Assistant schon gibt, etwa „Rolladen - Erdgeschoss“
    const own = new Set((info.voice || []).map((g) => g.entity_id));
    const groups = this._all.filter(
      (id) => id.startsWith("cover.") && !own.has(id) && Array.isArray(this._hass.states[id].attributes.entity_id),
    );
    const rows = (info.voice || [])
      .map((g) => {
        const names = [this._name(g.entity_id).replace(/^Facade Conductor /, ""), ...g.aliases];
        const clash = groups.filter((o) => names.some((n) => sameName(n, this._name(o))));
        const ideas = this._t(`alias_${g.kind}`, { name: g.name || "" })
          .split(", ")
          .filter((a) => !g.aliases.includes(a));
        return `<div class="alias">
          <label class="field">${esc(this._name(g.entity_id))}
            <input class="filter" data-alias="${esc(g.entity_id)}" value="${esc(g.aliases.join(", "))}" placeholder="${esc(this._t("alias_none"))}"></label>
          ${clash.length ? `<div class="hint">${esc(this._t("alias_clash", { names: clash.map((o) => this._name(o)).join(", ") }))}</div>` : ""}
          ${ideas.length ? `<div class="row start"><span class="muted">${esc(this._t("alias_ideas"))}</span>${ideas.map((a) => `<button class="btn2" data-alias-add="${esc(g.entity_id)}" data-value="${esc(a)}">+ ${esc(a)}</button>`).join("")}</div>` : ""}
        </div>`;
      })
      .join("");
    return [
      on.length ? on.join(" · ") : this._t("off"),
      `${this._hint("groups_hint")}
       <div class="row start">${GROUPS.map((g) => `<label class="switch"><input type="checkbox" data-group-level value="${g}" ${levels.has(g) ? "checked" : ""}> ${esc(this._t(`group_${g}`))}</label>`).join("")}</div>
       <h3>${esc(this._t("aliases"))}</h3>
       ${this._hint("aliases_hint")}
       ${rows || `<p class="muted">${esc(this._t("no_groups"))}</p>`}`,
    ];
  }

  _sec_heat(info) {
    const h = info.house;
    const weathers = this._all.filter((id) => id.startsWith("weather."));
    return [
      h.weather
        ? this._t("sum_heat", { t: h.hot_temperature, shade: info.positions.shade, weather: this._name(h.weather) })
        : this._t("sum_heat_off"),
      `<label class="field">${esc(this._t("weather_entity"))}
         ${this._combo("h-weather", "house", "weather", weathers, h.weather)}</label>
       <div class="positions">
         <label class="field">${esc(this._t("hot_temperature"))} ${this._houseInput("hot_temperature", 'type="number" min="10" max="40" step="0.5"')}</label>
         <label class="field">${esc(this._t("pos_shade"))} ${this._housePos("shade")}</label>
       </div>
       ${this._hint("heat_hint")}`,
    ];
  }

  _sec_daylight(info) {
    const h = info.house;
    const lux = this._all.filter(
      (id) => id.startsWith("sensor.") && this._hass.states[id].attributes.device_class === "illuminance",
    );
    const luxInput = (key) => this._houseInput(key, 'type="number" min="0" max="100000" step="50"');
    return [
      this._t("sum_daylight", { sensor: h.lux_sensor ? this._name(h.lux_sensor) : this._t("sun_position"), dark: h.lux_dark }),
      `<label class="field">${esc(this._t("lux_sensor"))}
         ${this._combo("h-lux_sensor", "house", "lux_sensor", lux, h.lux_sensor)}</label>
       <div class="positions">
         <label class="field">${esc(this._t("lux_dark"))} ${luxInput("lux_dark")}</label>
         <label class="field">${esc(this._t("lux_bright"))} ${luxInput("lux_bright")}</label>
       </div>
       ${this._hint("daylight_hint")}
       ${h.lux_sensor ? `<div class="daychart" id="daychart">${this._dayChart()}</div>` : ""}`,
    ];
  }

  // Kurve der letzten 24 Stunden; die Punkte kommen getrennt von info, siehe _loadDay
  _dayChart() {
    const d = this._logs?.daylight?.data;
    if (!d) return "";
    const h = this._info.house;
    const { time, hour } = this._clock();
    const label = Object.fromEntries(["day", "gloomy", "dusk", "night"].map((p) => [p, this._t(`phase_${p}`)]));
    // „jetzt“ nur mit einem frischen Punkt; meldet der Sensor seit Stunden nichts, steht dort kein alter Wert
    const last = d.points.at(-1)?.[0] > d.now - 300 ? d.points.at(-1) : null;
    const since = d.events.at(-1);
    const head = `<div class="row"><b>${esc(this._t("day_title"))}</b><span class="muted">${esc(
      last && since ? this._t("day_now", { v: Math.round(last[2]), phase: label[since[1]], time: time(since[0]) }) : "",
    )}</span></div>`;
    if (!d.points.length) return `${head}<p class="muted">${esc(this._t("day_empty"))}</p>`;
    // shortcut: die Breite gilt bis zum nächsten Nachladen der Kurve, nach einer Fensteränderung also bis zu einer Minute
    const box = this.shadowRoot.getElementById("daychart");
    if (box?.clientWidth) this._dayWidth = Math.max(320, Math.round(box.clientWidth));
    const svg = daylightSvg(d, {
      width: this._dayWidth,
      dark: Number(h.lux_dark),
      bright: Number(h.lux_bright),
      darkText: this._t("day_dark", { v: h.lux_dark }),
      brightText: this._t("day_bright", { v: h.lux_bright }),
      title: this._t("day_title"),
      label,
      pos: { ...this._info.positions, gloomy: this._info.positions.gloomy ?? this._info.positions.dusk },
      time,
      hour,
    });
    const key = (cls, text) => `<span><i class="key ${cls}"></i>${esc(this._t(text))}</span>`;
    return `${head}${svg}<div class="legend">${key("mean", "day_mean")}${key("raw", "day_raw")}${key("band", "day_band")}${key("mark", "day_marks")}</div>`;
  }

  // Kurve holen (Tageslicht oder Regen und Wind), danach jede Minute neu, solange sie zu sehen ist
  async _loadLog(kind) {
    const l = ((this._logs ??= {})[kind] ??= {});
    if (l.loading) return; // jedes Neuzeichnen fragt, die Antwort kommt nur einmal
    l.loading = true;
    clearTimeout(l.timer);
    try {
      l.data = await this._hass.callWS({ type: "facade_conductor/daylight", log: kind });
      l.at = Date.now();
    } catch (err) {
      return; // ohne Kurve weiter; der nächste Aufruf der Seite versucht es erneut
    } finally {
      l.loading = false;
    }
    const box = this.shadowRoot.getElementById(LOGS[kind]);
    // Panel inzwischen geschlossen: keinen neuen Abruf anstoßen, den niemand mehr beendet
    if (!box || !this.isConnected) return;
    // nur die Kurve tauschen: ein ganzes Neuzeichnen nähme eine laufende Eingabe mit
    box.innerHTML = kind === "rain" ? this._rainChart() : this._dayChart();
    l.timer = setTimeout(() => this.shadowRoot.getElementById(LOGS[kind]) && this._loadLog(kind), 60000);
  }

  // Uhrzeit in der Zeitzone, die Home Assistant für den Nutzer einstellt
  _clock() {
    const lang = this._hass.locale?.language || this._hass.language || "en";
    const timeZone = this._hass.locale?.time_zone === "server" ? this._hass.config.time_zone : undefined;
    const clock = new Intl.DateTimeFormat(lang, { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone });
    const hourOf = new Intl.DateTimeFormat("en", { hour: "numeric", hourCycle: "h23", timeZone });
    return { time: (t) => clock.format(new Date(t * 1000)), hour: (t) => Number(hourOf.format(new Date(t * 1000))) };
  }

  // Satz je Raum: warum gerade Regenschutz oder nicht, mit den Werten, nach denen FaCo entschieden hat
  _rainWhy(room, info) {
    const why = room.rain;
    if (!why) return "";
    const h = info.house;
    const n = info.rain_now || {};
    const num = (v) => (v == null ? "–" : Number(v).toLocaleString(this._hass.locale?.language, { maximumFractionDigits: 2 }));
    return this._t(`rain_why_${why.code}`, {
      rain: num(n.rain), min: num(h.rain_min), speed: num(n.wind), wind_min: num(h.wind_min),
      from: num(n.from), facing: num(room.facing), diff: num(why.diff),
    });
  }

  _rainChart() {
    const d = this._logs?.rain?.data;
    if (!d) return "";
    const info = this._info;
    const h = info.house;
    const { time, hour } = this._clock();
    const head = `<div class="row"><b>${esc(this._t("rain_chart_title"))}</b></div>`;
    if (!d.points.length) return `${head}<p class="muted">${esc(this._t("day_empty"))}</p>`;
    const box = this.shadowRoot.getElementById("rainchart");
    if (box?.clientWidth) this._dayWidth = Math.max(320, Math.round(box.clientWidth));
    const num = (v) => Number(v).toLocaleString(this._hass.locale?.language, { maximumFractionDigits: 2 });
    const common = { width: this._dayWidth, time, hour };
    const rain = lineSvg(d, { ...common, i: 1, cls: "rain", floor: 1, thr: Number(h.rain_min),
      thrText: `${num(h.rain_min)} mm/h`, title: this._t("rain_chart_rain") });
    const wind = lineSvg(d, { ...common, i: 2, cls: "wind", floor: 10, thr: Number(h.wind_min),
      thrText: `${num(h.wind_min)} km/h`, title: this._t("rain_chart_wind") });
    // je Raum die Schutzzeiten als Text: was der Graph zeigt, auch für Bildschirmleser
    const start = d.now - d.keep;
    const pts = d.points.filter((p) => p[0] >= start);
    const rooms = info.rooms.filter((r) => r.data.window_sensor).map((r) => {
      const spans = spansOf(pts, (p) => p[3]?.includes(r.id));
      const text = spans.slice(-6).map(([a, b]) => (b >= d.now - 60 ? this._t("rain_since", { t: time(a) }) : this._t("rain_span", { a: time(a), b: time(b) })));
      return `<li>${esc(spans.length ? this._t("rain_room_spans", { room: r.name, spans: (spans.length > 6 ? "… " : "") + text.join(", ") }) : this._t("rain_room_none", { room: r.name }))}</li>`;
    });
    const key = (cls, text) => `<span><i class="key ${cls}"></i>${esc(this._t(text))}</span>`;
    return `${head}${rain}${wind}<div class="legend">${key("rain", "rain_chart_rain")}${key("wind", "rain_chart_wind")}${key("prot", "rain_chart_band")}${key("thr", "rain_chart_thr")}</div>
      <ul class="rainrooms">${rooms.join("")}</ul>`;
  }

  _sec_weather(info) {
    const h = info.house;
    const sensors = (cls) =>
      this._all.filter((id) => id.startsWith("sensor.") && cls.includes(this._hass.states[id].attributes.device_class));
    // eine Summe in mm sieht nach starkem Regen aus, solange sie steht; gebraucht wird die Stärke in mm/h
    const total = (id) => {
      const a = this._hass.states[id]?.attributes || {};
      return id.startsWith("sensor.") && (a.device_class === "precipitation" || /^total/.test(a.state_class || "") || /^(mm|in)$/.test(a.unit_of_measurement || ""));
    };
    const rain = this._all.filter(
      (id) =>
        !total(id) &&
        ((id.startsWith("sensor.") && this._hass.states[id].attributes.device_class === "precipitation_intensity") ||
          (id.startsWith("binary_sensor.") && this._hass.states[id].attributes.device_class === "moisture") ||
          (/^(binary_)?sensor\./.test(id) && /rain|regen/.test(id))),
    );
    const rainWarn = h.rain_sensor && total(h.rain_sensor) ? `<div class="hint">${esc(this._t("rain_total"))}</div>` : "";
    const rooms = info.rooms.filter((r) => r.data.window_sensor && r.rain);
    const directions = this._all.filter((id) => id.startsWith("sensor.") && /wind.*(dir|richtung)|bearing/.test(id));
    const on = [
      h.outdoor_temp && h.rain_sensor && this._t("frost_short"),
      h.rain_sensor && this._t("rain_short"),
      h.wind_gust && this._t("wind_short"),
    ].filter(Boolean);
    const now = [info.frost && this._t("frost_now"), info.wind && this._t("wind_now")].filter(Boolean);
    return [
      now.length ? now.join(" · ") : on.length ? on.join(" · ") : this._t("off"),
      `<label class="field">${esc(this._t("outdoor_temp"))}
         ${this._combo("h-outdoor_temp", "house", "outdoor_temp", sensors(["temperature"]), h.outdoor_temp)}</label>
       <label class="field">${esc(this._t("outdoor_humidity"))}
         ${this._combo("h-outdoor_humidity", "house", "outdoor_humidity", sensors(["humidity"]), h.outdoor_humidity)}</label>
       <label class="field">${esc(this._t("rain_sensor"))}
         ${this._combo("h-rain_sensor", "house", "rain_sensor", rain, h.rain_sensor)}</label>
       ${rainWarn}
       ${this._hint("frost_hint")}
       <h3>${esc(this._t("rain_protection"))}</h3>
       <label class="field">${esc(this._t("rain_min"))}
         ${this._houseInput("rain_min", 'type="number" min="0.01" max="50" step="0.01"')}
         <span class="note">${esc(this._t("rain_min_note"))}</span></label>
       <label class="field">${esc(this._t("wind_direction"))}
         ${this._combo("h-wind_direction", "house", "wind_direction", directions, h.wind_direction)}</label>
       <label class="field">${esc(this._t("wind_speed"))}
         ${this._combo("h-wind_speed", "house", "wind_speed", sensors(["wind_speed"]), h.wind_speed)}</label>
       <label class="field">${esc(this._t("wind_min"))}
         ${this._houseInput("wind_min", 'type="number" min="0" max="30" step="1"')}
         <span class="note">${esc(this._t("wind_min_note"))}</span></label>
       <label class="field">${esc(this._t("pos_rain"))} ${this._housePos("rain")}
         <span class="note">${esc(this._t("rain_gap"))}</span></label>
       ${this._hint("rain_hint")}
       ${rooms.length ? `<h3>${esc(this._t("rain_rooms"))}</h3><ul class="rainrooms">${rooms
         .map((r) => `<li><b>${esc(r.name)}:</b> ${esc(this._rainWhy(r, info))}</li>`)
         .join("")}</ul>` : ""}
       ${h.rain_sensor ? `<div class="daychart" id="rainchart">${this._rainChart()}</div>` : ""}
       <h3>${esc(this._t("blinds"))}</h3>
       <label class="field">${esc(this._t("wind_gust"))}
         ${this._combo("h-wind_gust", "house", "wind_gust", sensors(["wind_speed"]), h.wind_gust)}</label>
       <div class="positions">
         <label class="field">${esc(this._t("wind_limit"))} ${this._houseInput("wind_limit", 'type="number" min="10" max="150" step="1"')}</label>
         <label class="field">${esc(this._t("slat_tilt"))} ${this._houseInput("slat_tilt", 'type="number" min="0" max="100" step="1"')}</label>
       </div>
       ${this._hint("blinds_hint")}`,
    ];
  }

  _sec_vacation(info) {
    const after = Number(info.house.vacation_after) || 0;
    return [
      info.vacation ? this._t("vacation_now") : after ? this._t("vacation_auto", { h: after }) : this._t("off"),
      `${info.vacation_entity ? `<label class="switch"><input type="checkbox" data-vacation ${this._hass.states[info.vacation_entity]?.state === "on" ? "checked" : ""}> ${esc(this._t("vacation_switch"))}</label>` : ""}
       <label class="field">${esc(this._t("vacation_after"))} ${this._houseInput("vacation_after", 'type="number" min="0" max="240" step="1"')}</label>
       ${this._hint("vacation_hint")}`,
    ];
  }

  _sec_behavior(info) {
    return [
      this._t("sum_behavior", { m: info.house.rest_minutes }),
      `<label class="field">${esc(this._t("rest_minutes"))}
         ${this._houseInput("rest_minutes", 'type="number" min="0" max="240" step="1"')}</label>
       ${this._hint("behavior_hint")}`,
    ];
  }

  _sec_about() {
    const version = this._t("version", { v: this._version || "?" });
    return [
      version,
      `<p class="muted">${esc(version)} ·
         <a href="https://github.com/SekaiMedia/FaCo" target="_blank" rel="noreferrer">GitHub</a> ·
         <a href="https://sekaimedia.de" target="_blank" rel="noreferrer">SekaiMedia</a></p>`,
    ];
  }

  // Quellen: alle gewählten Entitäten mit Zustand und dem Ort, an dem man sie einstellt
  _sources(info) {
    const h = info.house;
    const out = [];
    const add = (id, label, where, go) =>
      id && out.push({ id, label: this._t(label).replace(/, optional$/, ""), where, go, state: sourceState(id, this._hass.states[id]) });
    for (const [key, label, section] of HOUSE_SOURCES) add(h[key], label, this._t(`sec_${section}`), { section });
    for (const id of h.leave_enabled ? h.leave_contacts || [] : []) add(id, "leave_contacts", this._t("sec_leave"), { section: "leave" });
    for (const t of h.safety || []) add(t.entity, "situation_entity", this._t("sec_safety"), { section: "safety" });
    for (const r of info.rooms) {
      const go = (part) => ({ room: r.id, part });
      for (const id of r.data.covers || []) add(id, "src_cover", r.name, go("covers"));
      for (const [key, label, part] of ROOM_SOURCES) add(r.data[key], label, r.name, go(part));
      for (const s of r.data.situations || []) add(s.entity, "situation_entity", r.name, go("situations"));
    }
    return out;
  }

  // Quellen, die noch fehlen: Raumklima rechnet nur mit Temperatur drinnen und draußen
  _missing(info) {
    const rooms = info.rooms.filter((r) => r.data.humidity_sensor);
    const names = (list) => list.map((r) => r.name).join(", ");
    const out = [];
    const need = (label, what, list, go) =>
      list.length && out.push({ label: this._t(label), where: this._t(what, { rooms: names(list) }), go, state: "missing", rooms: list.map((r) => r.id) });
    if (!info.house.outdoor_temp) need("outdoor_temp", "needed_for_mold", rooms, { section: "weather" });
    if (!info.house.outdoor_humidity) need("outdoor_humidity", "needed_for_airing", rooms, { section: "weather" });
    for (const r of rooms.filter((x) => !x.data.cooling_sensor)) need("cooling_sensor", "needed_for_mold", [r], { room: r.id, part: "climate" });
    return out;
  }

  _sdot(state) {
    return `<span class="sdot ${state}" aria-hidden="true"></span>`;
  }

  _srcText(s) {
    return s.state === "ok" ? this._stateText(s.id) : this._t(`src_${s.state}`);
  }

  _goAttr(go) {
    return `data-go="${esc(JSON.stringify(go))}"`;
  }

  // Sprung zu einer Rubrik der Einstellungen oder einem Abschnitt eines Raums
  _go(go) {
    this._compassStop();
    if (go.section) {
      this._tab = "settings";
      this._section = go.section;
      this._open.add(go.section);
    } else {
      this._leaveRoom();
      this._tab = "rooms";
      this._room = go.room;
      this._part = go.part;
    }
    this._render();
  }

  // eine Zeile Zustand über den Räumen; Hinweise erscheinen nur, wenn sie gerade gelten
  _status(info, sources) {
    const h = info.house;
    const chips = [];
    const chip = (cls, icon, text, go) =>
      chips.push(
        `<${go ? "button" : "span"} class="pill ${cls}" ${go ? this._goAttr(go) : ""}><ha-icon icon="${icon}"></ha-icon>${esc(text)}</${go ? "button" : "span"}>`,
      );
    if (info.phase) chip("", info.phase === "night" ? "mdi:weather-night" : "mdi:weather-sunny", this._t(`phase_${info.phase}`));
    const weather = this._hass.states[h.weather];
    if (weather?.attributes.temperature != null) {
      // die Grenze daneben steht in °C
      const { temperature: raw, temperature_unit: unit } = weather.attributes;
      const t = unit === "°F" ? Math.round(((raw - 32) / 1.8) * 10) / 10 : raw;
      chip("", "mdi:thermometer", this._t("chip_outside", { t: `${t} °C`, limit: h.hot_temperature }), { section: "heat" });
    }
    if (info.vacation) chip("warn", "mdi:bag-suitcase", this._t("chip_vacation"), { section: "vacation" });
    if (info.persons.length) {
      const home = info.persons.filter((p) => this._hass.states[p.id]?.state === "home").length;
      chip("", "mdi:home-account", this._t("chip_home", { n: home, all: info.persons.length }));
    }
    // Schimmel: nur Räume mit Feuchtesensor, deren Messwerte gerade vollständig sind
    const climate = info.rooms.filter((r) => r.data.humidity_sensor);
    const complete = (r) =>
      h.outdoor_temp &&
      r.data.cooling_sensor &&
      [h.outdoor_temp, r.data.cooling_sensor, r.data.humidity_sensor].every((id) => sourceState(id, this._hass.states[id]) === "ok");
    const mold = worstMold(climate.filter(complete));
    if (mold) {
      const vars = { room: mold.name, rh: mold.humidity_spot };
      const text = this._t(`mold_${mold.mold}`, vars) + (mold.mold === "high" && mold.advice === "ventilate" ? ` · ${this._t("air_now")}` : "");
      chip({ low: "", medium: "warn", high: "bad" }[mold.mold], "mdi:water-percent", text, mold.mold === "low" ? null : { room: mold.id, part: "climate" });
    } else if (climate.length) {
      const gap = this._missing(info)[0] || sources.find((s) => s.go.part === "climate" && s.state !== "ok");
      if (gap) chip("warn", "mdi:water-alert", this._t("mold_missing", { what: gap.label }), gap.go);
    }
    return chips.length ? `<div class="status">${chips.join("")}</div>` : "";
  }

  // Quellen: zusammengeklappt nur die Probleme, auf Wunsch alle
  _sourcesCard(sources, missing) {
    const all = [...missing, ...sources];
    if (!all.length) return "";
    const ok = sources.filter((s) => s.state === "ok");
    const shown = this._allSources ? [...all.filter((s) => s.state !== "ok"), ...ok] : all.filter((s) => s.state !== "ok");
    const rows = shown
      .map(
        (s) => `<button class="src" ${this._goAttr(s.go)}>
          <span>${this._sdot(s.state)}${esc(s.id ? this._name(s.id) : s.label)}</span>
          <span class="muted">${esc([s.id && s.label, s.where, this._srcText(s)].filter(Boolean).join(" · "))}</span>
        </button>`,
      )
      .join("");
    return `<div class="card sources">
      <div class="row"><span>${this._sdot(worst(all.map((s) => s.state)))}${esc(this._t("sources_sum", { ok: ok.length, n: sources.length }))}</span>
        ${ok.length ? `<button class="btn2" data-all-sources>${esc(this._t(this._allSources ? "sources_less" : "sources_all"))}</button>` : ""}</div>
      ${rows}
    </div>`;
  }

  // Was gerade Fahrten verhindert oder kaputt ist. Ohne solches bleibt die Box weg.
  _alerts(info) {
    const out = [];
    if (info.mode === "off") out.push({ text: this._t("alert_off") });
    if (info.safety) {
      const name = info.safety === "alarm" ? this._t("alarm_action") : this._name(info.safety);
      // gefahren wird nur in Automatik; sonst nicht behaupten, die Räume stünden schon richtig
      out.push({ text: this._t(info.mode === "auto" ? "alert_safety" : "alert_safety_idle", { name }), go: { section: "safety" } });
    }
    for (const id of info.unreachable || []) {
      const room = info.rooms.find((r) => (r.data.covers || []).includes(id));
      if (!room) continue; // aus allen Räumen entfernt: nicht mehr Sache von Facade Conductor
      out.push({ text: this._t("alert_unreachable", { cover: this._name(id), room: room?.name ?? "" }), more: id });
    }
    if (info.frost) out.push({ text: this._t("frost_now"), go: { section: "weather" } });
    if (info.wind) out.push({ text: this._t("wind_now"), go: { section: "weather" } });
    return out;
  }

  _alertBox(info) {
    const alerts = this._alerts(info);
    if (!alerts.length) return "";
    const rows = alerts
      .map(
        (a) => `<div class="arow"><span>${esc(a.text)}</span>${
          a.more
            ? `<button class="btn2" data-more="${esc(a.more)}">${esc(this._t("details"))}</button>`
            : a.go
              ? `<button class="btn2" ${this._goAttr(a.go)}>${esc(this._t("alert_open"))}</button>`
              : ""
        }</div>`,
      )
      .join("");
    return `<section class="alerts" aria-labelledby="alerts-title"><h2 id="alerts-title">${esc(this._t("alert_title"))}</h2>${rows}</section>`;
  }

  _overview(info) {
    // „aus“ steht in der Fehlerbox; der Probelauf ist kein Fehler und bleibt ein Hinweis
    const hint = info.mode === "dry_run" ? `<div class="hint">${esc(this._t("hint_dry_run"))}</div>` : "";
    const alerts = this._alertBox(info);
    const sources = this._sources(info);
    const status = this._status(info, sources);
    if (!info.rooms.length) return `${alerts}${hint}${status}<div class="card"><p>${esc(this._t("no_rooms"))}</p></div>`;
    const features = [
      ["window_sensor", "mdi:window-closed-variant", "window"],
      ["cooling_sensor", "mdi:thermometer", "cooling"],
      ["humidity_sensor", "mdi:water-percent", "climate"],
      ["sleep_sensor", "mdi:sleep", "sleep"],
      ["wake_sensor", "mdi:alarm", "wake"],
    ];
    const cards = info.rooms
      .map((r) => {
        const icons = features
          .filter(([key]) => r.data[key])
          .map(([, icon, label]) => `<ha-icon icon="${icon}" title="${esc(this._t(label))}" aria-label="${esc(this._t(label))}"></ha-icon>`)
          .join("");
        const problems = sources.filter((s) => s.go.room === r.id && s.state !== "ok");
        const warn = problems.length
          ? `<button class="warnline" ${this._goAttr(problems[0].go)}>${this._sdot(problems[0].state)}${esc(
              `${this._name(problems[0].id)}: ${this._srcText(problems[0])}${problems.length > 1 ? ` (+${problems.length - 1})` : ""}`,
            )}</button>`
          : "";
        const pos = pct(r.position);
        // Raum nur mit Fensterkontakt: kein Ziel, aber der Fensterzustand zählt
        const windowOnly = !(r.data.covers || []).length;
        const reason = r.reason
          ? `<span class="chip" style="--c:${REASON_COLOR[r.reason] || "var(--secondary-text-color)"}">${esc(this._reasonText(r))}</span>`
          : `<span class="muted">${esc(windowOnly ? this._t("window_only") : this._t("waiting"))}</span>`;
        const resume =
          r.reason === "manual" && r.manual_entity
            ? `<button class="btn" data-resume="${esc(r.manual_entity)}">${esc(this._t("resume"))}</button>`
            : "";
        return `<div class="card">
          <div class="row"><h2>${esc(r.name)}</h2><span class="big">${esc(pos)}</span></div>
          <div class="bar"><span style="width:${Number(r.position) || 0}%"></span></div>
          <div class="row">${reason}<span class="muted">${esc(
            windowOnly
              ? `${this._t("window")}: ${r.data.window_sensor ? this._stateText(r.data.window_sensor) : this._t("no_contact")}`
              : `${this._t("target")} ${pct(r.target)}`,
          )}</span></div>
          ${warn}
          <div class="row">
            <span class="row start">${resume}<button class="btn2" data-open="${esc(r.id)}">${esc(this._t("settings"))}</button></span>
            <span class="feats">${icons}</span>
          </div>
        </div>`;
      })
      .join("");
    return `${alerts}${hint}${status}<div class="grid">${cards}</div>${this._sourcesCard(sources, this._missing(info))}`;
  }

  _rooms(info) {
    const used = new Set(info.rooms.map((r) => r.data.area));
    const free = Object.values(this._hass.areas || {})
      .filter((a) => !used.has(a.area_id))
      .sort((a, b) => a.name.localeCompare(b.name));
    if (!info.rooms.some((r) => r.id === this._room)) this._room = info.rooms[0]?.id ?? null;
    // links die Räume, unter dem gewählten seine Abschnitte mit Statuspunkt; rechts eine Karte
    const list = info.rooms
      .map((r) => {
        const open = r.id === this._room;
        const parts = open
          ? this._roomParts(r, info)
              .map(
                ({ p, state, count }) => `<button class="room sub" data-part="${p}" aria-current="${p === this._part}">
                  <span>${this._sdot(state || "none")}${esc(this._t(`part_${p}`))}</span>${count ? `<span class="muted">${count}</span>` : ""}</button>`,
              )
              .join("")
          : "";
        return `<button class="room nhead" data-room="${esc(r.id)}" aria-expanded="${open}"><span class="rname">${esc(r.name)}</span><span class="muted">${esc(pct(r.position))}</span></button>${parts}`;
      })
      .join("");
    const add = free.length
      ? `<div class="add">
          <select id="add-area" aria-label="${esc(this._t("choose_area"))}">
            <option value="">${esc(this._t("choose_area"))}</option>
            ${free.map((a) => `<option value="${esc(a.area_id)}">${esc(a.name)}</option>`).join("")}
          </select>
          <button class="btn" data-action="add">${esc(this._t("add_room"))}</button>
        </div>`
      : `<p class="muted">${esc(this._t("all_areas_used"))}</p>`;
    const room = info.rooms.find((r) => r.id === this._room);
    const head = room
      ? `<div class="row"><h2>${esc(room.name)} <span class="muted h2sub">· ${esc(this._t(`part_${this._part}`))}</span></h2>
          <span class="muted">${esc([room.reason ? this._reasonText(room) : "", room.target != null ? `${this._t("target")} ${pct(room.target)}` : ""].filter(Boolean).join(" · "))}</span></div>`
      : "";
    return `<div class="split">
      <nav class="card list" aria-label="${esc(this._t("tab_rooms"))}">${list}${add}</nav>
      <div class="card roomcard">${head}${room ? this._roomForm(room, info) : ""}</div>
    </div>`;
  }

  // Abschnitte eines Raums mit Punkt und Zähler: der Punkt sagt, ob ihre Quellen erreichbar sind
  _roomParts(room, info) {
    const d = room.data;
    const sources = [...this._missing(info), ...this._sources(info)].filter((s) => s.go.room === room.id);
    return ROOM_PARTS.map((p) => {
      const mine = (p === "overview" ? sources : sources.filter((s) => s.go.part === p)).map((s) => s.state);
      const state = mine.length ? worst(mine) : ["window", "climate", "sleep"].includes(p) ? "off" : null;
      const count = p === "covers" ? (d.covers || []).length : p === "situations" ? (d.situations || []).length : 0;
      return { p, state, count };
    });
  }

  // Übersicht eines Raums: gewählte Entitäten und die eigenen von Facade Conductor. Zeile = Detailfenster
  // von Home Assistant, daneben Entitäts-ID kopieren und zum Abschnitt springen.
  _roomOverview(room, info) {
    const sources = this._sources(info).filter((s) => s.go.room === room.id);
    const missing = this._missing(info).filter((s) => s.rooms.includes(room.id));
    const ok = sources.filter((s) => s.state === "ok").length;
    const kind = (id) => this._t(`kind_${id.split(".")[0]}`);
    const row = ({ id, name, role, state, value, go }) => `<div class="erow">
        <button class="emain" ${id ? `data-more="${esc(id)}"` : this._goAttr(go)} aria-label="${esc(this._t(id ? "details" : "choose_now"))}: ${esc(name)}">
          ${this._sdot(state)}<span class="ename"><span>${esc(name)}</span><span class="muted">${esc(id || this._t("src_missing"))}</span></span>
          <span class="muted erole">${esc(role)}</span><span class="evalue ${state === "ok" ? "" : "warn"}">${esc(value)}</span>
        </button>
        ${id ? `<button class="icon" data-copy="${esc(id)}" title="${esc(this._t("copy_id"))}" aria-label="${esc(this._t("copy_id"))}">${ICON_COPY}</button>` : `<span></span>`}
        ${go ? `<button class="icon" ${this._goAttr(go)} title="${esc(this._t("to_section"))}" aria-label="${esc(this._t("to_section"))}">${ICON_TUNE}</button>` : `<span></span>`}
      </div>`;
    const chosen = [
      ...sources.map((s) => ({ id: s.id, name: this._name(s.id), role: s.label, state: s.state, value: this._srcText(s), go: s.go })),
      ...missing.map((s) => ({ id: null, name: s.label, role: s.where, state: s.state, value: this._t("src_missing"), go: s.go })),
    ];
    const own = (room.entities || []).map((id) => ({
      id, name: this._name(id).replace(new RegExp(`^${room.name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s+`), ""),
      role: kind(id), state: sourceState(id, this._hass.states[id]), value: this._stateText(id), go: null,
    }));
    const chips = [
      `<span class="pill">${this._sdot(worst(sources.map((s) => s.state)))}${esc(this._t("sources_sum", { ok, n: sources.length }))}</span>`,
      ...missing.map((m) => `<button class="pill warn" ${this._goAttr(m.go)}>${this._sdot("missing")}${esc(`${m.label}: ${this._t("src_missing")}`)}</button>`),
    ];
    const rain = info.house.rain_sensor && room.data.window_sensor && room.rain
      ? `<p class="rainwhy"><b>${esc(this._t("rain_protection"))}:</b> ${esc(this._rainWhy(room, info))}</p>` : "";
    return `<div class="status">${chips.join("")}</div>${rain}
      ${chosen.length ? `<h3>${esc(this._t("chosen_entities"))}</h3><div class="elist">${chosen.map(row).join("")}</div>` : ""}
      ${own.length ? `<h3>${esc(this._t("own_entities"))}</h3><div class="elist">${own.map(row).join("")}</div>` : ""}`;
  }

  // Entitäts-ID in die Zwischenablage. Ohne HTTPS sperrt der Browser navigator.clipboard, dann der alte Weg.
  async _copy(text) {
    let done = false;
    try {
      if (window.isSecureContext && navigator.clipboard) {
        await navigator.clipboard.writeText(text);
        done = true;
      }
    } catch (err) {
      done = false;
    }
    if (!done) {
      const area = Object.assign(document.createElement("textarea"), { value: text });
      area.setAttribute("readonly", "");
      area.style.cssText = "position:fixed;opacity:0;pointer-events:none";
      this.shadowRoot.append(area);
      area.select();
      try {
        done = document.execCommand("copy");
      } catch (err) {
        done = false;
      }
      area.remove();
    }
    this._flash(this._t(done ? "copied" : "copy_failed", { id: text }));
  }

  // natives Detailfenster von Home Assistant für eine Entität
  _moreInfo(entityId) {
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
  }

  // Suchbare Auswahl statt <select>: Tippen filtert nach Name, Entitäts-ID und Bereich
  _combo(id, kind, key, ids, selected) {
    this._combos[id] = { kind, key, ids: [...new Set([...ids, ...(selected ? [selected] : [])])] };
    return `<div class="combo" data-combo="${id}">
      <input id="${id}" class="combo-input" role="combobox" aria-autocomplete="list" aria-expanded="false"
        aria-controls="${id}-list" autocomplete="off" placeholder="${esc(this._t("search"))}"
        value="${esc(selected ? this._name(selected) : "")}" data-selected="${esc(selected || "")}">
      ${selected ? `<button class="combo-clear" aria-label="${esc(this._t("clear"))}">×</button>` : ""}
      <ul id="${id}-list" class="combo-list" role="listbox" hidden></ul>
    </div>${selected && kind !== "draft" ? this._stateLine(selected) : ""}`;
  }

  // Zustand unter einer gewählten Entität: Wert oder warum keiner kommt
  _stateLine(id) {
    const state = sourceState(id, this._hass.states[id]);
    return `<span class="cstate">${this._sdot(state)}${esc(state === "ok" ? this._stateText(id) : this._t(`src_${state}`))}</span>`;
  }

  _searchText(id) {
    return `${this._name(id)} ${id} ${this._hass.areas?.[this._area(id)]?.name || ""}`.toLowerCase();
  }

  _bindCombo(combo, onPick) {
    const input = combo.querySelector("input");
    const list = combo.querySelector("ul");
    const { ids } = this._combos[combo.dataset.combo];
    const selectedName = () => (input.dataset.selected ? this._name(input.dataset.selected) : "");
    let shown = [];
    let active = -1;
    let items = null;
    const draw = () => {
      // erst beim Öffnen und nur einmal je Liste sortieren, danach nur noch filtern
      items ??= ids.map((id) => [id, this._searchText(id), this._name(id)]).sort((a, b) => COLLATOR.compare(a[2], b[2]));
      // steht noch der gewählte Name im Feld, alles zeigen
      const query = input.value === selectedName() ? "" : input.value;
      shown = items
        .filter(([, text]) => matches(query, text))
        .slice(0, 50)
        .map(([id]) => id);
      active = Math.min(active, shown.length - 1);
      list.innerHTML = shown.length
        ? shown
            .map((id, i) => {
              const area = this._hass.areas?.[this._area(id)]?.name;
              return `<li role="option" id="${combo.dataset.combo}-o${i}" data-i="${i}" aria-selected="${i === active}">
                <span>${esc(this._name(id))}</span><span class="muted">${esc(area ? `${area} · ${id}` : id)}</span></li>`;
            })
            .join("")
        : `<li class="muted">${esc(this._t("no_match"))}</li>`;
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      if (active >= 0) input.setAttribute("aria-activedescendant", `${combo.dataset.combo}-o${active}`);
      else input.removeAttribute("aria-activedescendant");
      list.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" });
    };
    const close = () => {
      list.hidden = true;
      active = -1;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    };
    const choose = (i) => {
      const id = shown[i];
      if (!id) return;
      input.dataset.selected = id;
      input.value = this._name(id);
      close();
      onPick(id);
    };
    // nach Auswahl oder Neuzeichnen kommt der Fokus zurück, ohne die Liste wieder zu öffnen
    input.addEventListener("focus", () => this._calmFocus || (input.select(), draw()));
    input.addEventListener("input", () => ((active = 0), draw()));
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        active = Math.max(0, Math.min(shown.length - 1, active + (e.key === "ArrowDown" ? 1 : -1)));
        draw();
      } else if (e.key === "Enter") {
        e.preventDefault();
        choose(Math.max(active, 0));
      } else if (e.key === "Escape") {
        input.value = selectedName();
        close();
      }
    });
    input.addEventListener("blur", () => ((input.value = selectedName()), close()));
    // mousedown statt click, sonst schließt blur die Liste vor der Auswahl
    list.addEventListener("mousedown", (e) => {
      e.preventDefault();
      const item = e.target.closest("li[data-i]");
      if (item) choose(Number(item.dataset.i));
    });
    combo.querySelector(".combo-clear")?.addEventListener("click", () => {
      input.dataset.selected = "";
      input.value = "";
      // der Knopf verschwindet mit der Auswahl; der Fokus bleibt im Feld
      this._calm(input);
      onPick(null);
    });
  }

  _filterCovers() {
    this.shadowRoot.querySelectorAll("[data-cover-label]").forEach((label) => {
      label.hidden = !label.querySelector("input").checked && !matches(this._coverFilter, label.dataset.coverLabel);
    });
  }

  // Die Kacheln holt der Kartendienst von Home Assistant (ab 2026.9): Direkt beim Browser sperrt OpenStreetMap
  // sie, weil Home Assistant den Referer immer weglässt. Ein img schickt keinen Kopf mit, daher das Token.
  async _openMap() {
    const room = this._room;
    let token;
    try {
      ({ token } = await this._hass.callWS({ type: "map_tiles/access_token" }));
    } catch (err) {
      this._fail(this._t("error", { msg: err.message || err.code }));
      return;
    }
    // inzwischen anderer Raum oder Kompass: die Karte käme ungefragt
    if (this._room !== room || this._compass) return;
    this._map = { room, token };
    this._render();
  }

  // Karte über dem Haus: OpenStreetMap-Kacheln in Zoomstufe 19, Norden oben. Erst aufs Fenster tippen,
  // dann davor nach draußen; aus den beiden Punkten ergibt sich die Blickrichtung in Grad.
  _mapView() {
    const m = this._map;
    const { latitude: lat, longitude: lon } = this._hass.config;
    const zoom = 19;
    const n = 2 ** zoom;
    const rad = (lat * Math.PI) / 180;
    const xt = ((lon + 180) / 360) * n;
    const yt = ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * n;
    const [cx, cy] = [Math.floor(xt), Math.floor(yt)];
    const home = [(xt - cx + 1) * 256, (yt - cy + 1) * 256];
    const tiles = [-1, 0, 1]
      .flatMap((dy) => [-1, 0, 1].map((dx) => [dx, dy]))
      .map(([dx, dy]) => `<img alt="" src="/api/map_tiles/raster/${zoom}/${cx + dx}/${cy + dy}.png?token=${encodeURIComponent(m.token)}" style="left:${(dx + 1) * 33.3333}%;top:${(dy + 1) * 33.3333}%">`)
      .join("");
    const ray = (deg, r) => [m.win[0] + r * Math.sin((deg * Math.PI) / 180), m.win[1] - r * Math.cos((deg * Math.PI) / 180)];
    let overlay = `<circle cx="${home[0]}" cy="${home[1]}" r="6" fill="#03a9f4" stroke="#fff" stroke-width="2"/>`;
    if (m.win) overlay += `<circle cx="${m.win[0]}" cy="${m.win[1]}" r="9" fill="#ff9800" stroke="#fff" stroke-width="3"/>`;
    if (m.win && m.deg != null) {
      const [a, b, tip] = [ray(m.deg - 45, 220), ray(m.deg + 45, 220), ray(m.deg, 150)];
      overlay =
        `<path d="M${m.win[0]} ${m.win[1]} L${a[0]} ${a[1]} A220 220 0 0 1 ${b[0]} ${b[1]} Z" fill="rgba(255,152,0,.25)"/>` +
        `<line x1="${m.win[0]}" y1="${m.win[1]}" x2="${tip[0]}" y2="${tip[1]}" stroke="#ff9800" stroke-width="6" stroke-linecap="round"/>` +
        overlay;
    }
    const name = m.deg == null ? "" : this._dirName(m.deg);
    return `<div class="mapbox">
        <p class="muted">${esc(this._t(m.win ? "map_step2" : "map_step1"))}</p>
        <div class="map" data-map>
          ${tiles}
          <svg viewBox="0 0 768 768" aria-hidden="true">${overlay}</svg>
          <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">© OpenStreetMap</a>
        </div>
        ${m.deg != null ? `<p><b>${Math.round(m.deg)}°, ${esc(name)}</b> · ${esc(this._t("map_range", { from: Math.round((m.deg + 315) % 360), to: Math.round((m.deg + 45) % 360) }))}</p>` : ""}
        <div class="row start">
          ${m.deg != null ? `<button class="btn" data-map-save>${esc(this._t("map_save"))}</button>` : ""}
          <button class="btn2" data-map-cancel>${esc(this._t("map_cancel"))}</button>
        </div>
      </div>`;
  }

  _dirName(deg) {
    return this._t(`dir_${DIRECTIONS.slice(1)[Math.round(deg / 45) % 8]}`);
  }

  // Kompass des Handys: am Fenster stehen, Oberkante nach draußen
  _compassView() {
    const c = this._compass;
    const cancel = `<button class="btn2" data-compass-cancel>${esc(this._t("map_cancel"))}</button>`;
    if (!window.isSecureContext) return `<div class="mapbox"><p class="muted">${esc(this._t("compass_https"))}</p><div>${cancel}</div></div>`;
    return `<div class="mapbox">
        <p class="muted">${esc(this._t("compass_how"))}</p>
        <p><b id="compass-deg">${esc(c.deg == null ? this._t("compass_wait") : `${Math.round(c.deg)}°, ${this._dirName(c.deg)}`)}</b></p>
        <div class="row start">
          <button class="btn" data-compass-save ${c.deg == null ? "disabled" : ""}>${esc(this._t("map_save"))}</button>
          ${cancel}
        </div>
      </div>`;
  }

  _compassStart() {
    const onTurn = (e) => {
      const deg = heading(e);
      if (deg == null || !this._compass) return;
      this._compass.deg = deg;
      const out = this.shadowRoot.getElementById("compass-deg");
      if (out) out.textContent = `${Math.round(deg)}°, ${this._dirName(deg)}`;
      this.shadowRoot.querySelector("[data-compass-save]")?.removeAttribute("disabled");
    };
    const start = () => {
      window.addEventListener("deviceorientationabsolute", onTurn);
      window.addEventListener("deviceorientation", onTurn);
      this._compass.stop = () => {
        window.removeEventListener("deviceorientationabsolute", onTurn);
        window.removeEventListener("deviceorientation", onTurn);
      };
    };
    // iPhone und neuere Chrome fragen erst um Erlaubnis, und das nur direkt nach einem Tippen
    const ask = window.DeviceOrientationEvent?.requestPermission;
    const denied = () => this._flash(this._t("compass_denied"));
    if (ask) ask.call(window.DeviceOrientationEvent).then((r) => (r === "granted" ? start() : denied()), denied);
    else start();
  }

  _isContact(id) {
    return id.startsWith("binary_sensor.") && WINDOW_CLASSES.includes(this._hass.states[id]?.attributes.device_class);
  }

  _leaveRoom() {
    this._compassStop();
    this._map = null;
    this._draft = {};
    this._coverFilter = "";
    // die Felder heißen in jedem Raum gleich: ein Fehler samt Eingabe darf nicht in den nächsten Raum wandern
    this._errors.clear();
  }

  _compassStop() {
    this._compass?.stop?.();
    this._compass = null;
  }

  _roomForm(room, info) {
    const d = room.data;
    const all = this._all;
    // gewählte Rollläden bleiben in der Liste, auch wenn es sie gerade nicht gibt; sonst gingen sie beim Speichern verloren
    const covers = [...new Set([...all.filter((id) => id.startsWith("cover.")), ...(d.covers || [])])]
      .sort(
        (a, b) =>
          (this._area(b) === d.area) - (this._area(a) === d.area) || this._name(a).localeCompare(this._name(b)),
      );
    const chosen = new Set(d.covers || []);
    // Kontakte, dazu Griffe mit drei Zuständen als Sensor oder Auswahl
    const windows = all.filter(
      (id) => this._isContact(id) || (/^(sensor|select|input_select)\./.test(id) && /fenster|window|griff|handle/.test(id)),
    );
    const sleepers = all.filter(
      (id) =>
        /^(binary_sensor|input_boolean|switch)\./.test(id) ||
        (id.startsWith("sensor.") && this._hass.states[id].attributes.device_class === "power"),
    );
    const own = d.positions || {};
    const pause = d.advanced || {};
    const windowNow = d.window_sensor ? ` · ${esc(this._stateText(d.window_sensor))}` : "";
    const coverLabel = (id) => {
      const state = this._hass.states[id];
      const kind =
        state?.attributes.device_class === "curtain"
          ? this._t("curtain")
          : state?.attributes.device_class === "blind" || state?.attributes.supported_features & 128
            ? this._t("blind")
            : "";
      return `<label data-cover-label="${esc(this._searchText(id))}"><input type="checkbox" data-cover value="${esc(id)}" ${chosen.has(id) ? "checked" : ""}><span>${esc(this._name(id))}${
        kind ? ` <span class="muted">· ${esc(kind)}</span>` : ""
      }${chosen.has(id) ? this._stateLine(id) : ""}</span></label>`;
    };
    const rest = covers.filter((id) => !chosen.has(id));
    // ein Abschnitt zur Zeit; welcher, wählt die Leiste links unter dem Raum
    const parts = {
      overview: this._part === "overview" ? this._roomOverview(room, info) : "",
      covers: `
      <div class="card">
        <h3>${esc(this._t("covers"))}</h3>
        ${this._hint("covers_hint")}
        ${chosen.size ? `<div class="checks open">${[...chosen].map(coverLabel).join("")}</div>` : `<div class="hint">${esc(this._t("no_covers"))}</div>`}
        <details class="sub" data-section="covers-more" ${this._open.has("covers-more") || !chosen.size ? "open" : ""}>
          <summary>${esc(this._t("more_covers", { n: rest.length }))}</summary>
          <input id="f-cover-filter" class="filter" type="search" placeholder="${esc(this._t("filter_covers"))}"
            aria-label="${esc(this._t("filter_covers"))}" value="${esc(this._coverFilter)}">
          <div class="checks">${rest.map(coverLabel).join("")}</div>
        </details>
      </div>`,
      window: `
      <div class="card">
        <h3>${esc(this._t("window"))}${windowNow}</h3>
        <label class="field">${esc(this._t("window_sensor"))}
          ${this._combo("f-window", "room", "window_sensor", windows, d.window_sensor)}</label>
        <label class="field">${esc(this._t("window_tilt"))}
          ${this._combo("f-tilt", "room", "window_tilt_sensor", all.filter((id) => id.startsWith("binary_sensor.")), d.window_tilt_sensor)}</label>
        <label class="field">${esc(this._t("window_means"))}
          <select id="f-means" data-field="window_means">
            ${["tilted", "open"].map((m) => `<option value="${m}" ${(d.window_means || "tilted") === m ? "selected" : ""}>${esc(this._t(`means_${m}`))}</option>`).join("")}
          </select></label>
        ${this._hint("window_means_hint")}
        <label class="switch"><input type="checkbox" id="f-door" ${(d.door ?? DOOR_CLASSES.includes(this._hass.states[d.window_sensor]?.attributes.device_class)) ? "checked" : ""}> ${esc(this._t("door_protect"))}</label>
        ${this._hint("door_protect_hint")}
      </div>`,
      situations: `
      <div class="card">
        <h3>${esc(this._t("situations"))}</h3>
        ${this._hint("situations_hint")}
        ${(d.situations || [])
          .map(
            (sit, i) => `<div class="row">
              <span>${esc(this._t("situation_row", {
                name: this._name(sit.entity),
                states: sit.states.join(", "),
                pos: sit.position == null ? this._t("hold") : `${sit.position} %`,
              }))}</span>
              <button class="btn2" data-sit-del="${i}">${esc(this._t("remove"))}</button>
            </div>`,
          )
          .join("") || `<p class="muted">${esc(this._t("no_situations"))}</p>`}
        <div class="positions bottom">
          <label class="field">${esc(this._t("situation_entity"))}
            ${this._combo("s-entity", "draft", "situation", this._all, this._draft.situation)}</label>
          <label class="field">${esc(this._t("situation_states"))}
            <input id="s-states" class="filter" value="${esc(this._draft.states || "")}" placeholder="on"></label>
          <label class="field">${esc(this._t("situation_position"))}
            <input id="s-pos" type="number" min="0" max="100" step="1" value="${esc(this._draft.position ?? "")}" placeholder="${esc(this._t("hold"))}"></label>
        </div>
        <div><button class="btn" data-action="sit-add">${esc(this._t("add_situation"))}</button></div>
      </div>`,
      sun: `
      <div class="card">
        <h3>${esc(this._t("sun"))}</h3>
        <label class="field">${esc(this._t("direction"))}
          <select id="f-direction" data-direction>
            ${d.direction_deg != null ? `<option value="custom" selected>${esc(this._t("dir_custom", { deg: Math.round(d.direction_deg) }))}</option>` : ""}
            ${DIRECTIONS.map((x) => `<option value="${x}" ${d.direction_deg == null && (d.direction || "none") === x ? "selected" : ""}>${esc(this._t(`dir_${x}`))}</option>`).join("")}
          </select></label>
        ${this._hint("direction_hint")}
        ${(d.covers || []).length > 1
          ? `<details class="sub" ${Object.keys(d.cover_directions || {}).length ? "open" : ""}><summary>${esc(this._t("cover_directions"))}</summary>
              ${this._hint("cover_directions_hint")}
              <div class="positions">${d.covers
                .map(
                  (c) => `<label class="field">${esc(this._name(c))}
                    <input type="number" min="0" max="359" step="1" data-cover-dir="${esc(c)}"
                      value="${esc((d.cover_directions || {})[c] ?? "")}" placeholder="${esc(this._t("like_room"))}"></label>`,
                )
                .join("")}</div></details>`
          : ""}
        ${
          this._map && this._map.room === room.id
            ? this._mapView()
            : this._compass && this._compass.room === room.id
              ? this._compassView()
              : `<div class="row start"><button class="btn2" data-map-open>${esc(this._t("map_open"))}</button>${
                  "DeviceOrientationEvent" in window ? `<button class="btn2" data-compass>${esc(this._t("compass_open"))}</button>` : ""
                }</div>`
        }
      </div>`,
      climate: `
      <div class="card">
        <h3>${esc(this._t("cooling"))}</h3>
        <label class="field">${esc(this._t("cooling_sensor"))}
          ${this._combo("f-cooling", "room", "cooling_sensor", this._all.filter((id) => id.startsWith("sensor.") && this._hass.states[id].attributes.device_class === "temperature"), d.cooling_sensor)}</label>
        <label class="field">${esc(this._t("cooling_above"))}
          <input id="f-cooling-above" type="number" min="10" max="40" step="0.5" data-field="cooling_above"
            value="${esc(d.cooling_above ?? "")}" placeholder="24"></label>
        <label class="switch"><input type="checkbox" id="f-cooling-outside" ${d.cooling_outside ? "checked" : ""}> ${esc(this._t("cooling_outside"))}</label>
        ${d.cooling_outside && !info.house.outdoor_temp ? `<div class="hint">${esc(this._t("cooling_outside_missing"))}</div>` : ""}
        ${this._hint("cooling_hint")}
      </div>
      <div class="card">
        <h3>${esc(this._t("climate"))}</h3>
        <label class="field">${esc(this._t("humidity_sensor"))}
          ${this._combo("f-humidity", "room", "humidity_sensor", all.filter((id) => id.startsWith("sensor.") && this._hass.states[id].attributes.device_class === "humidity"), d.humidity_sensor)}</label>
        <div class="positions">
          <label class="field">${esc(this._t("insulation"))}
            <input id="f-insulation" type="number" min="0.3" max="1" step="0.05" data-field="insulation" value="${esc(d.insulation ?? "")}" placeholder="0.7"></label>
          <label class="field">${esc(this._t("wall_sensor"))}
            ${this._combo("f-wall", "room", "wall_sensor", all.filter((id) => id.startsWith("sensor.") && this._hass.states[id].attributes.device_class === "temperature"), d.wall_sensor)}</label>
        </div>
        ${!d.cooling_sensor || !info.house.outdoor_temp ? `<div class="hint">${esc(this._t("climate_missing"))}</div>` : ""}
        ${this._hint("climate_hint")}
      </div>`,
      sleep: `
      <div class="card">
        <h3>${esc(this._t("sleep"))}</h3>
        <label class="field">${esc(this._t("sleep_sensor"))}
          ${this._combo("f-sleep", "room", "sleep_sensor", sleepers, d.sleep_sensor)}</label>
        ${this._hint("sleep_hint")}
        ${(d.sleep_sensor || "").startsWith("sensor.")
          ? `<label class="field">${esc(this._t("sleep_watts"))}
              <input id="f-watts" type="number" min="0" max="3000" step="0.5" data-field="sleep_watts"
                value="${esc(d.sleep_watts ?? "")}" placeholder="5"></label>
             ${this._hint("sleep_watts_hint")}`
          : ""}
        <label class="field">${esc(this._t("wake_minutes"))}
          <input id="f-wake" type="number" min="0" max="120" step="1" data-field="sleep_wake_minutes"
            value="${esc(d.sleep_wake_minutes ?? "")}" placeholder="${esc(this._t("wake_now"))}"></label>
        ${this._hint("wake_minutes_hint")}
        <div class="row start">
          <label class="field">${esc(this._t("pause_start"))}
            <input id="f-pause-start" ${TIME_FIELD} data-pause="sleep_pause_start" value="${esc((pause.sleep_pause_start || "").slice(0, 5))}"></label>
          <label class="field">${esc(this._t("pause_end"))}
            <input id="f-pause-end" ${TIME_FIELD} data-pause="sleep_pause_end" value="${esc((pause.sleep_pause_end || "").slice(0, 5))}"></label>
        </div>
        ${this._hint("pause_hint")}
      </div>
      <div class="card">
        <h3>${esc(this._t("wake"))}</h3>
        <label class="field">${esc(this._t("wake_sensor"))}
          ${this._combo("f-wake-sensor", "room", "wake_sensor", this._all.filter((id) => id.startsWith("input_datetime.") || (id.startsWith("sensor.") && this._hass.states[id].attributes.device_class === "timestamp")), d.wake_sensor)}</label>
        <div class="positions">
          <label class="field">${esc(this._t("wake_lead"))}
            <input id="f-wake-lead" type="number" min="0" max="120" step="1" data-field="wake_lead" value="${esc(d.wake_lead ?? "")}" placeholder="0"></label>
          <label class="field">${esc(this._t("wake_dark"))}
            <select id="f-wake-wait" data-wake-wait>
              <option value="" ${d.wake_wait ? "" : "selected"}>${esc(this._t("wake_gap"))}</option>
              <option value="1" ${d.wake_wait ? "selected" : ""}>${esc(this._t("wake_wait"))}</option>
            </select></label>
        </div>
        ${this._hint("wake_hint")}
      </div>`,
      more: `
      <div class="card">
        <h3>${esc(this._t("speaker"))}</h3>
        <label class="field">${esc(this._t("speaker_room"))}
          ${this._combo("f-speaker", "room", "speaker", all.filter((id) => id.startsWith("notify.")), d.speaker)}</label>
        ${this._hint("speaker_hint")}
      </div>
      <div class="card">
        <h3>${esc(this._t("positions"))}</h3>
        ${this._hint("positions_hint")}
        <div class="positions">
          ${POSITIONS.map(
            (k) => `<label class="field">${esc(this._t(`pos_${k}`))}
              <input id="f-pos-${k}" type="number" min="0" max="100" step="1" data-pos="${k}"
                value="${esc(own[k])}" placeholder="${esc(info.positions[k] == null ? this._t("like_dusk") : this._t("like_house", { v: info.positions[k] }))}"></label>`,
          ).join("")}
        </div>
      </div>
      <div><button class="btn danger" data-action="remove">${esc(this._t("remove_room"))}</button></div>`,
    };
    return parts[this._part] || this._roomOverview(room, info);
  }

  // Bedienen

  _bind() {
    const root = this.shadowRoot;
    // Tageslichtkurve sichtbar: holen, wenn noch keine da ist oder sie älter als eine Minute ist
    for (const [kind, id] of Object.entries(LOGS)) {
      if (root.getElementById(id) && !(Date.now() - this._logs?.[kind]?.at < 60000)) this._loadLog(kind);
    }
    root.querySelectorAll("[data-tab]").forEach((el) =>
      el.addEventListener("click", () => (this._compassStop(), (this._tab = el.dataset.tab), this._render())),
    );
    root.querySelectorAll("[data-resume]").forEach((el) =>
      el.addEventListener("click", () => this._service("switch", "turn_off", { entity_id: el.dataset.resume }, 2500)),
    );
    root.querySelectorAll("[data-open]").forEach((el) =>
      el.addEventListener("click", () => (this._leaveRoom(), (this._tab = "rooms"), (this._room = el.dataset.open), this._render())),
    );
    root.querySelectorAll("[data-go]").forEach((el) => el.addEventListener("click", () => this._go(JSON.parse(el.dataset.go))));
    root.querySelectorAll("[data-more]").forEach((el) => el.addEventListener("click", () => this._moreInfo(el.dataset.more)));
    root.querySelectorAll("[data-copy]").forEach((el) => el.addEventListener("click", () => this._copy(el.dataset.copy)));
    root.querySelector("[data-all-sources]")?.addEventListener("click", () => ((this._allSources = !this._allSources), this._render()));
    root.querySelectorAll("[data-sec]").forEach((el) =>
      el.addEventListener("click", () => ((this._section = el.dataset.sec), this._render())),
    );
    root.querySelectorAll("[data-part]").forEach((el) =>
      el.addEventListener("click", () => (this._compassStop(), (this._map = null), (this._part = el.dataset.part), this._render())),
    );
    root.querySelector("[data-help]")?.addEventListener("click", () => ((this._help = !this._help), this._render()));
    root.querySelectorAll("[data-section]").forEach((el) =>
      el.addEventListener("toggle", () => (el.open ? this._open.add(el.dataset.section) : this._open.delete(el.dataset.section))),
    );
    root.querySelectorAll("[data-room]").forEach((el) =>
      el.addEventListener("click", () => (this._leaveRoom(), (this._room = el.dataset.room), this._render())),
    );
    root.querySelectorAll("[data-mode]").forEach((el) =>
      el.addEventListener("click", () =>
        this._service("select", "select_option", { entity_id: this._info.mode_entity, option: el.dataset.mode }, 300),
      ),
    );
    // Fehler am Feld: zeigen und true, sonst einen alten Fehler dort löschen und false
    const invalid = (el, text) => {
      const sel = this._selector(el);
      if (!text) {
        if (this._errors.delete(sel)) this._showErrors();
        return false;
      }
      this._errors.set(sel, { text, value: el.classList.contains("combo-input") ? undefined : el.value });
      this._showErrors();
      this._announce(el, text);
      return true;
    };
    // mehrere Felder, die zusammen gespeichert werden: alle prüfen, damit jeder Fehler an seinem Feld steht
    const invalidAny = (els, allowEmpty) => els.map((el) => invalid(el, this._check(el, allowEmpty))).includes(true);

    root.querySelector("[data-action=add]")?.addEventListener("click", async () => {
      const select = root.getElementById("add-area");
      const area = select.value;
      if (invalid(select, area ? null : this._t("err_pick_area"))) return;
      const result = await this._call({ type: "facade_conductor/room/add", area }, undefined, "#add-area");
      if (result) {
        this._leaveRoom();
        this._room = result.id;
      }
    });
    root.querySelector("[data-action=remove]")?.addEventListener("click", () => {
      const room = this._info.rooms.find((r) => r.id === this._room);
      if (room && confirm(this._t("confirm_remove", { name: room.name }))) {
        this._leaveRoom();
        this._call({ type: "facade_conductor/room/remove", room_id: room.id });
      }
    });

    const saveHouse = (changes, field = null) => {
      const { positions, ...rest } = changes;
      Object.assign(this._info.house, rest);
      if (positions) Object.assign(this._info.positions, positions);
      return this._call({ type: "facade_conductor/house/update", changes }, undefined, field);
    };
    root.querySelectorAll("[data-house]").forEach((el) =>
      el.addEventListener("change", () => {
        const key = el.dataset.house;
        const field = this._selector(el);
        if (el.tagName === "SELECT") return saveHouse({ [key]: el.value || null }, field);
        // Pflichtfeld: leer wird nicht gespeichert, der Hinweis nennt den bisherigen Wert
        const old = this._info.house[key];
        if (invalid(el, this._check(el, false, el.dataset.time === undefined ? old : String(old ?? "").slice(0, 5)))) return;
        if (el.dataset.time !== undefined) return saveHouse({ [key]: `${parseTime(el.value)}:00` }, field);
        const value = Number(el.value);
        // dunkel muss unter hell liegen, sonst wechselt der Tag ständig; der Server lehnt es sonst ohne Feldbezug ab
        const lux = { ...this._info.house, [key]: value };
        if (key === "lux_dark" || key === "lux_bright") {
          // geprüft wird gegen den gespeicherten Nachbarn; dessen nie gespeicherte Eingabe samt Hinweis fällt weg
          const other = key === "lux_dark" ? "lux_bright" : "lux_dark";
          if (this._errors.delete(`#h-${other}`)) {
            root.getElementById(`h-${other}`).value = this._info.house[other];
            this._showErrors();
          }
          if (invalid(el, lux.lux_dark >= lux.lux_bright ? this._t("err_lux_order") : null)) return;
        }
        saveHouse({ [key]: value }, field);
      }),
    );
    root.querySelectorAll("[data-hpos]").forEach((el) =>
      el.addEventListener("change", () => {
        const key = el.dataset.hpos;
        // der dunkle Tag darf leer sein: wie Dämmerung
        if (invalid(el, this._check(el, key === "gloomy", this._info.positions[key]))) return;
        saveHouse({ positions: { [key]: num(el.value) } }, this._selector(el));
      }),
    );

    root.getElementById("l-enabled")?.addEventListener("change", (e) => saveHouse({ leave_enabled: e.target.checked }));
    root.querySelector("[data-all-contacts]")?.addEventListener("change", (e) => ((this._allContacts = e.target.checked), this._render()));
    root.querySelectorAll("[data-leave-contact]").forEach((el) =>
      el.addEventListener("change", () =>
        saveHouse({ leave_contacts: [...root.querySelectorAll("[data-leave-contact]:checked")].map((c) => c.value) }),
      ),
    );
    root.querySelectorAll("[data-leave-person]").forEach((el) =>
      el.addEventListener("change", () =>
        saveHouse({
          leave_exclude_persons: [...root.querySelectorAll("[data-leave-person]:not(:checked)")].map((c) => c.value),
        }),
      ),
    );
    root.querySelectorAll("[data-leave-test]").forEach((el) =>
      el.addEventListener("click", () =>
        this._call({ type: "facade_conductor/leave/test", person: el.dataset.leaveTest }, this._t("test_sent")),
      ),
    );

    const save = (changes, field = null) => {
      // sofort übernehmen, sonst springt das Feld bis zum Nachladen auf den alten Wert
      const room = this._info.rooms.find((r) => r.id === this._room);
      room.data = { ...room.data, ...changes };
      return this._call({ type: "facade_conductor/room/update", room_id: this._room, changes }, undefined, field);
    };
    root.querySelectorAll(".combo").forEach((combo) =>
      this._bindCombo(combo, (value) => {
        const { kind, key } = this._combos[combo.dataset.combo];
        if (kind === "draft") {
          // Vorschlag für die Zustände: ein Fernseher ist auch bei Pause „an“
          const field = key === "safety" ? "xstates" : "states";
          this._draft = { ...this._draft, [key]: value, [field]: suggestStates(value || "") };
          const states = root.getElementById(key === "safety" ? "x-states" : "s-states");
          if (states) states.value = this._draft[field];
          // Auswahl und Vorschlag kommen ohne input-Ereignis: die erledigten Hinweise hier räumen
          if (value) this._errors.delete(`#${CSS.escape(combo.dataset.combo)}`);
          if (states?.value) this._errors.delete(`#${states.id}`);
          this._showErrors();
          return;
        }
        (kind === "house" ? saveHouse : save)({ [key]: value }, `#${CSS.escape(combo.dataset.combo)}`);
      }),
    );
    root.getElementById("f-cover-filter")?.addEventListener("input", (e) => {
      this._coverFilter = e.target.value;
      this._filterCovers();
    });
    this._filterCovers();
    root.getElementById("s-states")?.addEventListener("input", (e) => (this._draft.states = e.target.value));
    root.getElementById("s-pos")?.addEventListener("input", (e) => (this._draft.position = e.target.value));
    // Entwurf prüfen: jeder fehlende oder falsche Teil an seinem Feld; true heißt, er ist vollständig
    const draftOk = (entityId, statesId, posIds, entity, states) =>
      ![
        invalid(root.getElementById(entityId), entity ? null : this._t("err_pick_entity")),
        invalid(root.getElementById(statesId), states.length ? null : this._t("err_states")),
        invalidAny(posIds.map((id) => root.getElementById(id)), true),
      ].includes(true);
    // Entwurf erst nach geglücktem Speichern leeren, sonst ist die Eingabe bei einem Fehler weg
    const addDraft = async (saving) => {
      const draft = this._draft;
      this._draft = {};
      if (!(await saving)) {
        this._draft = draft;
        this._render();
      }
    };
    root.querySelector("[data-action=sit-add]")?.addEventListener("click", () => {
      const states = splitList(this._draft.states);
      if (!draftOk("s-entity", "s-states", ["s-pos"], this._draft.situation, states)) return;
      const room = this._info.rooms.find((r) => r.id === this._room);
      const position = num(this._draft.position);
      const entity = this._draft.situation;
      addDraft(save({ situations: [...(room.data.situations || []), { entity, states, position }] }));
    });
    root.getElementById("x-states")?.addEventListener("input", (e) => (this._draft.xstates = e.target.value));
    root.getElementById("x-home")?.addEventListener("input", (e) => (this._draft.home = e.target.value));
    root.getElementById("x-away")?.addEventListener("input", (e) => (this._draft.away = e.target.value));
    root.querySelector("[data-action=safety-add]")?.addEventListener("click", () => {
      const states = splitList(this._draft.xstates);
      if (!draftOk("x-entity", "x-states", ["x-home", "x-away"], this._draft.safety, states)) return;
      const trigger = { entity: this._draft.safety, states, home: num(this._draft.home), away: num(this._draft.away) };
      addDraft(saveHouse({ safety: [...(this._info.house.safety || []), trigger] }));
    });
    root.querySelectorAll("[data-safety-del]").forEach((el) =>
      el.addEventListener("click", () => {
        // der Fokus bleibt auf „Entfernen“ der nächsten Zeile; war es die letzte, geht er zu „Hinzufügen“
        this._fallback = "[data-action=safety-add]";
        saveHouse({ safety: (this._info.house.safety || []).filter((_, i) => i !== Number(el.dataset.safetyDel)) });
      }),
    );
    root.getElementById("f-wake-wait")?.addEventListener("change", (e) => save({ wake_wait: e.target.value === "1" }));
    root.querySelectorAll("[data-notify]").forEach((el) =>
      el.addEventListener("change", () => saveHouse({ [el.dataset.notify]: el.checked })),
    );
    root.getElementById("f-direction")?.addEventListener("change", (e) => {
      if (e.target.value !== "custom") save({ direction: e.target.value, direction_deg: null });
    });
    root.querySelector("[data-map-open]")?.addEventListener("click", () => this._openMap());
    root.querySelector("[data-map-cancel]")?.addEventListener("click", () => ((this._map = null), this._render()));
    root.querySelector("[data-map-save]")?.addEventListener("click", () => {
      const deg = Math.round(this._map.deg);
      this._map = null;
      save({ direction_deg: deg });
    });
    root.querySelector("[data-map]")?.addEventListener("click", (e) => {
      if (e.target.closest("a")) return; // der Link zu OpenStreetMap ist kein Punkt auf der Karte
      const box = e.currentTarget.getBoundingClientRect();
      const point = [((e.clientX - box.left) / box.width) * 768, ((e.clientY - box.top) / box.height) * 768];
      const m = this._map;
      if (!m.win || m.deg != null) Object.assign(m, { win: point, deg: null });
      // Norden ist oben: Winkel im Uhrzeigersinn von Norden
      else m.deg = ((Math.atan2(point[0] - m.win[0], m.win[1] - point[1]) * 180) / Math.PI + 360) % 360;
      this._render();
    });
    root.querySelector("[data-compass]")?.addEventListener("click", () => {
      this._map = null;
      this._compass = { room: this._room, deg: null };
      this._render();
      if (window.isSecureContext) this._compassStart();
    });
    root.querySelector("[data-compass-cancel]")?.addEventListener("click", () => (this._compassStop(), this._render()));
    root.querySelector("[data-compass-save]")?.addEventListener("click", () => {
      const deg = Math.round(this._compass.deg);
      this._compassStop();
      save({ direction_deg: deg });
    });
    root.querySelector("[data-vacation]")?.addEventListener("change", (e) =>
      this._service("switch", e.target.checked ? "turn_on" : "turn_off", { entity_id: this._info.vacation_entity }, 1000),
    );
    root.getElementById("f-door")?.addEventListener("change", (e) => save({ door: e.target.checked }));
    root.getElementById("f-cooling-outside")?.addEventListener("change", (e) => save({ cooling_outside: e.target.checked }));
    root.querySelectorAll("[data-cover-dir]").forEach((el) =>
      el.addEventListener("change", () => {
        const fields = [...root.querySelectorAll("[data-cover-dir]")];
        if (invalidAny(fields, true)) return;
        const dirs = {};
        fields.forEach((i) => i.value !== "" && (dirs[i.dataset.coverDir] = Number(i.value)));
        save({ cover_directions: dirs }, this._selector(el));
      }),
    );
    root.querySelectorAll("[data-group-level]").forEach((el) =>
      el.addEventListener("change", () =>
        saveHouse({ groups: [...root.querySelectorAll("[data-group-level]:checked")].map((c) => c.value) }),
      ),
    );
    const saveAliases = (entityId, aliases) => {
      this._info.voice.find((g) => g.entity_id === entityId).aliases = aliases;
      return this._call({ type: "facade_conductor/aliases", entity_id: entityId, aliases });
    };
    root.querySelectorAll("[data-alias]").forEach((el) =>
      el.addEventListener("change", () =>
        saveAliases(el.dataset.alias, splitList(el.value)),
      ),
    );
    root.querySelectorAll("[data-alias-add]").forEach((el) =>
      el.addEventListener("click", () => {
        const group = this._info.voice.find((g) => g.entity_id === el.dataset.aliasAdd);
        saveAliases(group.entity_id, [...group.aliases, el.dataset.value]);
        this._render();
      }),
    );
    root.querySelectorAll("[data-sit-del]").forEach((el) =>
      el.addEventListener("click", () => {
        const room = this._info.rooms.find((r) => r.id === this._room);
        this._fallback = "[data-action=sit-add]";
        save({ situations: (room.data.situations || []).filter((_, i) => i !== Number(el.dataset.sitDel)) });
      }),
    );
    root.querySelectorAll("[data-cover]").forEach((el) =>
      el.addEventListener("change", () =>
        save({ covers: [...root.querySelectorAll("[data-cover]:checked")].map((c) => c.value) }),
      ),
    );
    root.querySelectorAll("[data-field]").forEach((el) =>
      el.addEventListener("change", () => {
        if (el.type === "number" && invalid(el, this._check(el, true))) return;
        save({ [el.dataset.field]: el.value || null }, this._selector(el));
      }),
    );
    root.querySelectorAll("[data-pause]").forEach((el) =>
      el.addEventListener("change", () => {
        const fields = [...root.querySelectorAll("[data-pause]")];
        if (invalidAny(fields, true)) return;
        const advanced = {};
        fields.forEach((p) => (advanced[p.dataset.pause] = p.value ? parseTime(p.value) : null));
        save({ advanced }, this._selector(el));
      }),
    );
    root.querySelectorAll("[data-pos]").forEach((el) =>
      el.addEventListener("change", () => {
        const fields = [...root.querySelectorAll("[data-pos]")];
        if (invalidAny(fields, true)) return;
        const positions = {};
        fields.forEach((p) => (positions[p.dataset.pos] = num(p.value)));
        save({ positions }, this._selector(el));
      }),
    );
  }
}

const STYLE = `
  :host { display: block; min-height: 100vh; background: var(--primary-background-color); color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
  .toolbar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; min-height: 56px; padding: 4px 16px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); }
  .title { flex: 1; font-size: 20px; }
  /* Ecken im ganzen Panel: Karten 12px, Bedienelemente 8px, kleine Marken 6px; rund bleiben nur Statuspunkte */
  /* flex: none: lieber über den Rand ragen als das „?“ abschneiden; schmal rücken die Knöpfe zusammen, damit 320px reichen */
  .modebar { display: inline-flex; flex: none; border: 1px solid currentColor; border-radius: 8px; overflow: hidden; }
  /* overflow: hidden schneidet einen Fokusring außen ab, darum nach innen */
  .modebar button:focus-visible { outline: 2px solid currentColor; outline-offset: -4px; }
  .seg { display: inline-flex; }
  .seg button { font: inherit; font-size: 14px; display: inline-flex; align-items: center; gap: 8px; min-height: 36px; padding: 0 14px; background: none; border: 0; border-left: 1px solid currentColor; color: inherit; cursor: pointer; opacity: .75; }
  .seg button:first-child { border-left: 0; }
  .seg button[aria-checked="true"] { background: rgba(255,255,255,.2); opacity: 1; font-weight: 500; }
  .dot { width: 8px; height: 8px; border-radius: 50%; }
  .dot.off { background: #9e9e9e; } .dot.dry_run { background: #ffb74d; } .dot.auto { background: #81c784; }
  .tabs { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; padding: 0 16px; border-bottom: 1px solid var(--divider-color); background: var(--card-background-color); }
  .tabs button { font: inherit; font-size: 14px; font-weight: 500; min-height: 48px; padding: 0 16px; background: none; border: 0; border-bottom: 3px solid transparent; color: var(--secondary-text-color); cursor: pointer; }
  .tabs button[aria-selected="true"] { color: var(--primary-color); border-bottom-color: var(--primary-color); }
  .content { padding: 16px; max-width: 1200px; display: flex; flex-direction: column; gap: 16px; }
  .card { background: var(--card-background-color); border-radius: var(--ha-card-border-radius, 12px); border: 1px solid var(--divider-color); padding: 16px; display: flex; flex-direction: column; gap: 12px; color: inherit; font: inherit; text-align: left; }
  h2 { margin: 0; font-size: 18px; font-weight: 500; } h3 { margin: 0; font-size: 16px; font-weight: 500; }
  .prow { display: grid; grid-template-columns: minmax(0, 1fr) 72px 96px; align-items: center; gap: 4px 12px; max-width: 560px; padding: 8px 0; }
  .prow + .prow { border-top: 1px solid var(--divider-color); }
  .prow .pos { grid-column: 3; text-align: right; white-space: nowrap; }
  .prow .time, .prow .pct { box-sizing: border-box; }
  .prow label:has(+ .pos) { grid-column: 1 / 3; }
  .prow .ferr { grid-column: 1 / -1; }
  .prow .pct { width: 72px; }
  input.time { width: 72px; }
  .section { background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: var(--ha-card-border-radius, 12px); }
  .section > summary { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 16px; padding: 14px 16px; min-height: 24px; cursor: pointer; list-style: none; }
  .section > summary::-webkit-details-marker { display: none; }
  .section > summary::before { content: "▸"; color: var(--secondary-text-color); transition: transform .15s; }
  .section[open] > summary::before { transform: rotate(90deg); }
  .s-title { font-size: 16px; font-weight: 500; }
  .s-sum { font-size: 14px; color: var(--secondary-text-color); }
  .s-body { display: flex; flex-direction: column; gap: 12px; padding: 0 16px 16px; }
  .help { font: inherit; font-size: 14px; font-weight: 700; min-width: 36px; min-height: 36px; padding: 0 12px; border: 0; border-left: 1px solid currentColor; background: none; color: inherit; cursor: pointer; }
  .help:hover, .help[aria-expanded="true"] { background: rgba(255,255,255,.2); }
  @media (max-width: 400px) { .seg button { padding: 0 8px; gap: 6px; } .help { padding: 0 8px; min-width: 32px; } }
  .helpbox { background: var(--card-background-color); border-bottom: 1px solid var(--divider-color); padding: 4px 16px; font-size: 14px; }
  .helpbox p { margin: 8px 0; }
  .combo { position: relative; }
  /* border-box zählt den Rand mit: 42 px wie die übrigen Felder mit 40 px Inhalt und Rand */
  .combo input.combo-input { width: 100%; box-sizing: border-box; min-height: 42px; padding-right: 36px; }
  .combo-clear { position: absolute; right: 4px; top: 4px; width: 32px; height: 32px; border: 0; border-radius: 8px; background: none; color: var(--secondary-text-color); font-size: 20px; cursor: pointer; }
  .combo-list { position: absolute; z-index: 5; left: 0; right: 0; top: 100%; margin: 2px 0 0; padding: 4px 0; list-style: none; max-height: 280px; overflow: auto; background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 6px; box-shadow: 0 4px 12px rgba(0, 0, 0, .3); }
  .combo-list li { display: flex; flex-direction: column; gap: 2px; padding: 6px 12px; font-size: 14px; color: var(--primary-text-color); cursor: pointer; }
  .combo-list li[aria-selected="true"], .combo-list li[data-i]:hover { background: rgba(var(--rgb-primary-color, 3, 169, 244), .15); }
  .combo-list li .muted { font-size: 12px; }
  input.filter { max-width: 320px; }
  .alias { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; }
  .mapbox { display: flex; flex-direction: column; gap: 8px; }
  .map { position: relative; width: 100%; max-width: 768px; aspect-ratio: 1; overflow: hidden; border-radius: 8px; cursor: crosshair; background: #ddd; }
  .map img { position: absolute; width: 33.334%; height: 33.334%; }
  .map svg { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; }
  .map a { position: absolute; right: 0; bottom: 0; padding: 6px 8px; font-size: 12px; background: rgba(255, 255, 255, .85); color: #005a9c; cursor: pointer; }
  .muted { color: var(--secondary-text-color); font-size: 14px; margin: 0; }
  .hint { background: rgba(255, 166, 0, .15); border-radius: 8px; padding: 10px 14px; font-size: 14px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }
  .btn2 { font: inherit; font-size: 14px; font-weight: 500; min-height: 36px; padding: 0 14px; border-radius: 8px; border: 1px solid var(--divider-color); background: none; color: var(--primary-text-color); cursor: pointer; }
  .row { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
  .row.start { justify-content: flex-start; }
  .big { font-size: 24px; }
  .bar { height: 6px; border-radius: 3px; background: var(--divider-color); overflow: hidden; }
  .bar span { display: block; height: 100%; background: var(--primary-color); }
  .chip { font-size: 13px; font-weight: 500; padding: 4px 10px; border-radius: 6px; color: var(--c); border: 1px solid var(--c); }
  .split { display: grid; grid-template-columns: minmax(200px, 260px) minmax(0, 1fr); gap: 16px; align-items: start; }
  @media (max-width: 760px) { .split { grid-template-columns: 1fr; } }
  .list { gap: 4px; padding: 8px; }
  .room { font: inherit; display: flex; justify-content: space-between; align-items: center; gap: 8px; min-height: 44px; padding: 8px 12px; border: 0; border-radius: 8px; background: none; color: inherit; cursor: pointer; text-align: left; }
  .room[aria-current="true"] { background: rgba(var(--rgb-primary-color, 3, 169, 244), .2); }
  .add { display: flex; flex-direction: column; gap: 8px; border-top: 1px solid var(--divider-color); padding-top: 12px; margin-top: 8px; }
  .field { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: var(--secondary-text-color); }
  select, input[type=number], input.time, input.combo-input, input.filter { font: inherit; font-size: 15px; min-height: 40px; padding: 0 10px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--secondary-background-color, transparent); color: var(--primary-text-color); }
  .checks { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(280px, 100%), 1fr)); gap: 4px 16px; max-height: 260px; overflow: auto; }
  .checks label { display: flex; align-items: center; gap: 8px; min-height: 44px; font-size: 14px; min-width: 0; overflow-wrap: anywhere; }
  .switch { display: flex; align-items: center; gap: 8px; }
  .person { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
  .positions { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 12px; }
  /* Eingabezeilen ohne Zustandszeile: Felder unten bündig, auch wenn eine Beschriftung umbricht */
  .positions.bottom { align-items: end; }
  .btn { font: inherit; font-size: 14px; font-weight: 500; min-height: 40px; padding: 0 16px; border-radius: 8px; border: 0; background: var(--primary-color); color: var(--text-primary-color, #fff); cursor: pointer; }
  .btn.danger { background: none; border: 1px solid var(--error-color, #db4437); color: var(--error-color, #db4437); }
  .sdot { display: inline-block; flex: none; width: 8px; height: 8px; border-radius: 50%; margin-right: 8px; vertical-align: 1px; }
  .sdot.ok { background: var(--success-color, #43a047); } .sdot.unknown, .sdot.missing { background: var(--warning-color, #ffa600); }
  .sdot.down, .sdot.gone { background: var(--error-color, #db4437); } .sdot.off { background: var(--disabled-color, #bdbdbd); }
  .status { display: flex; flex-wrap: wrap; gap: 8px; }
  .pill { font: inherit; font-size: 13px; display: inline-flex; align-items: center; gap: 6px; min-height: 32px; padding: 0 12px; border-radius: 8px; border: 0; background: var(--secondary-background-color, rgba(127,127,127,.12)); color: var(--primary-text-color); --mdc-icon-size: 18px; }
  button.pill { cursor: pointer; }
  .pill.warn { background: rgba(255, 166, 0, .18); } .pill.bad { background: rgba(219, 68, 55, .18); }
  .feats { display: inline-flex; gap: 6px; color: var(--secondary-text-color); --mdc-icon-size: 20px; }
  .warnline, .src { font: inherit; font-size: 14px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 4px 12px; padding: 8px 0; border: 0; background: none; color: var(--primary-text-color); text-align: left; cursor: pointer; }
  .warnline { display: block; padding: 0; }
  .src { border-top: 1px solid var(--divider-color); }
  .cstate { display: block; font-size: 13px; color: var(--secondary-text-color); margin-top: 2px; }
  .checks.open { max-height: none; }
  /* Gruppenköpfe der Seitenleisten (Räume, Einstellungen): Seitenhintergrund, also eine Stufe dunkler als die Karte */
  .nhead { display: flex; justify-content: space-between; align-items: center; gap: 8px; min-height: 44px; padding: 8px 12px; border-radius: 8px; font-weight: 500; background: var(--primary-background-color, rgba(0, 0, 0, .12)); }
  .grp-h { margin: 8px 0 -8px; font-size: 14px; color: var(--secondary-text-color); }
  .alerts { display: flex; flex-direction: column; gap: 4px; padding: 12px 16px; border-radius: var(--ha-card-border-radius, 12px); background: rgba(219, 68, 55, .14); border: 1px solid rgba(219, 68, 55, .45); }
  .alerts h2 { font-size: 16px; margin: 0 0 4px; }
  .arow { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; min-height: 40px; }
  .qhelp { font-size: 14px; }
  .qhelp summary { display: inline-flex; align-items: center; gap: 8px; min-height: 32px; cursor: pointer; list-style: none; color: var(--secondary-text-color); }
  .qhelp summary::-webkit-details-marker { display: none; }
  .qhelp .q { display: inline-grid; place-items: center; width: 22px; height: 22px; border-radius: 6px; border: 1px solid currentColor; font-size: 13px; font-weight: 500; }
  .qhelp[open] summary { color: var(--primary-text-color); }
  .qhelp p { margin: 4px 0 0 30px; }
  .room.sub { position: relative; min-height: 40px; padding-left: 28px; }
  .room.sub > span { display: flex; align-items: baseline; }
  /* feine Linie mitten in der Lücke zwischen zwei Unterpunkten, ab der Einrückung */
  .room.sub + .room.sub::before { content: ""; position: absolute; left: 28px; right: 12px; top: -2px; border-top: 1px solid var(--divider-color); }
  .sdot.none { background: none; }
  .h2sub { font-size: inherit; font-weight: 400; }
  /* Raumseite: eine Karte rechts, ihre Abschnitte darin flach, durch Linien getrennt */
  .roomcard .card { border: 0; border-top: 1px solid var(--divider-color); border-radius: 0; padding: 16px 0 0; background: none; }
  .elist { display: flex; flex-direction: column; }
  .erow { display: grid; grid-template-columns: minmax(0, 1fr) 40px 40px; align-items: center; gap: 4px; border-top: 1px solid var(--divider-color); }
  .emain { font: inherit; display: grid; grid-template-columns: 16px minmax(0, 2fr) minmax(0, 1.2fr) minmax(0, 1fr); align-items: center; gap: 12px; min-height: 52px; padding: 4px 8px; border: 0; border-radius: 8px; background: none; color: var(--primary-text-color); text-align: left; cursor: pointer; }
  .emain:hover, .emain:focus-visible { background: rgba(127, 127, 127, .12); }
  .ename { display: flex; flex-direction: column; min-width: 0; }
  .ename > span, .erole { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ename .muted { font-size: 12px; }
  .evalue { text-align: right; } .evalue.warn { color: var(--warning-color, #ffa600); }
  .icon { width: 40px; height: 40px; display: grid; place-items: center; border: 0; border-radius: 8px; background: none; color: var(--secondary-text-color); cursor: pointer; }
  .icon:hover, .icon:focus-visible { background: rgba(127, 127, 127, .12); color: var(--primary-text-color); }
  /* schmal: Wert unter den Namen, sonst schneidet „nicht erreichbar“ den Namen ab */
  @media (max-width: 560px) { .emain { grid-template-columns: 16px minmax(0, 1fr); row-gap: 2px; } .erole { display: none; } .evalue { grid-column: 2; text-align: left; font-size: 13px; } }
  .daychart { display: flex; flex-direction: column; gap: 6px; border-top: 1px solid var(--divider-color); padding-top: 12px; }
  .daysvg { width: 100%; height: auto; font-size: 11px; }
  .daysvg text { fill: var(--secondary-text-color); }
  .daysvg text.label { fill: var(--primary-text-color); }
  .daysvg .grid { stroke: var(--divider-color); stroke-width: .5; }
  .daysvg rect.night { fill: rgba(127, 127, 127, .22); } .daysvg rect.dusk, .daysvg rect.gloomy { fill: rgba(127, 127, 127, .1); }
  .daysvg .band { fill: rgba(255, 166, 0, .15); }
  .daysvg .thr { stroke-dasharray: 5 4; } .daysvg .thr.bright { stroke: var(--warning-color, #ffa600); } .daysvg .thr.dark { stroke: var(--info-color, #039be5); }
  .daysvg .raw { fill: none; stroke: var(--secondary-text-color); stroke-width: 1; opacity: .6; }
  .daysvg .mean { fill: none; stroke: var(--primary-color); stroke-width: 2.5; stroke-linejoin: round; }
  .daysvg .mark { stroke: var(--primary-text-color); stroke-width: 1; } .daysvg .mark.time { stroke-dasharray: 2 3; }
  .daysvg .prot { fill: rgba(3, 155, 229, .14); }
  .daysvg path.rain { fill: none; stroke: var(--info-color, #039be5); stroke-width: 2; stroke-linejoin: round; }
  .daysvg path.wind { fill: none; stroke: var(--warning-color, #ffa600); stroke-width: 2; stroke-linejoin: round; }
  .daysvg .thr.rain { stroke: var(--info-color, #039be5); } .daysvg .thr.wind { stroke: var(--warning-color, #ffa600); }
  .key.rain { background: var(--info-color, #039be5); } .key.wind { background: var(--warning-color, #ffa600); }
  .key.thr { height: 0; border-top: 2px dashed var(--secondary-text-color); }
  .key.prot { height: 10px; vertical-align: -1px; background: rgba(3, 155, 229, .25); }
  .rainwhy { margin: 0; font-size: 14px; line-height: 1.5; }
  .rainrooms { margin: 0; padding-left: 18px; font-size: 14px; line-height: 1.5; }
  .field .note { font-size: 12px; line-height: 1.4; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: var(--secondary-text-color); }
  .key { display: inline-block; width: 14px; height: 3px; margin-right: 6px; vertical-align: 3px; }
  .key.mean { background: var(--primary-color); } .key.raw { height: 1px; background: var(--secondary-text-color); }
  .key.band { height: 10px; vertical-align: -1px; background: rgba(255, 166, 0, .3); } .key.mark { width: 1px; height: 12px; vertical-align: -2px; background: var(--primary-text-color); }
  .toast { position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%); background: #323232; color: #fff; padding: 12px 20px; border-radius: 8px; font-size: 14px; }
  /* Meldebereiche bleiben im Baum (Live-Bereich), leer nehmen sie keinen Platz ein */
  .toast:empty, .errbar:empty { padding: 0; }
  .errbar { position: fixed; bottom: 80px; left: 50%; transform: translateX(-50%); width: max-content; max-width: calc(100% - 32px); box-sizing: border-box; display: flex; align-items: center; gap: 8px; background: #b71c1c; color: #fff; padding: 4px 4px 4px 16px; border-radius: 8px; font-size: 14px; }
  .errbar .icon { color: inherit; font-size: 20px; }
  .errbar .icon:hover, .errbar .icon:focus-visible { background: rgba(255, 255, 255, .2); }
  .errbar .icon:focus-visible { outline: 2px solid #fff; outline-offset: -2px; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
  .ferr { display: block; margin-top: 4px; padding-left: 8px; border-left: 3px solid var(--error-color, #db4437); color: var(--primary-text-color); font-size: 13px; }
  [aria-invalid="true"] { border-color: var(--error-color, #db4437) !important; }
`;

if (!customElements.get("facade-conductor-panel")) customElements.define("facade-conductor-panel", FacadeConductorPanel);
