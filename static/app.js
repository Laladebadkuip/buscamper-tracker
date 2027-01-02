"use strict";

/* Buscamper Tracker dashboard. Data formats: docs/contract.md.
   Advert text is untrusted: it only reaches the page through textContent, and links and images must be https. */

/* ---------------------------------------------------------------- helpers */
const $ = (sel, root = document) => root.querySelector(sel);
const clone = (v) => structuredClone(v);
const sortedLists = (key, v) => (Array.isArray(v) ? [...v].sort() : v);
const sameFilters = (a, b) => JSON.stringify(a, sortedLists) === JSON.stringify(b, sortedLists);
const SVG_NS = "http://www.w3.org/2000/svg";

function fill(el, props, children) {
  for (const [key, value] of Object.entries(props || {})) {
    if (value == null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat().filter((c) => c != null && c !== false && c !== ""));
  return el;
}
const h = (tag, props, ...children) => fill(document.createElement(tag), props, children);
const svg = (tag, props, ...children) => fill(document.createElementNS(SVG_NS, tag), props, children);
const icon = (name) => svg("svg", { class: "icon", "aria-hidden": "true" }, svg("use", { href: `#i-${name}` }));

function httpsUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.href : null;
  } catch { return null; }
}
const link = (url, props, ...children) => h("a", { href: url, target: "_blank", rel: "noopener noreferrer", ...props }, ...children);

/* ------------------------------------------------- Dutch names and numbers */
const nf = new Intl.NumberFormat("nl-NL");
const euro = (v) => (v == null ? "Prijs onbekend" : `€\u00a0${nf.format(v)}`);
const km = (v) => `${nf.format(v)}\u00a0km`;
const metres = (cm) => (cm / 100).toLocaleString("nl-NL", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const length = (l) => `${l.length_est ? "≈\u00a0" : ""}${metres(l.length_cm)}\u00a0m`;
const plural = (n, one, many) => `${nf.format(n)} ${n === 1 ? one : many}`;
const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const date = (ts) => new Date(ts * 1000).toLocaleDateString("nl-NL", { day: "numeric", month: "short", year: "numeric" });
const COUNTRY = { NL: "Nederland", DE: "Duitsland", BE: "België" };
const STRIPES = { NL: ["#AE1C28", "#FFFFFF", "#21468B"], DE: ["#000000", "#DD0000", "#FFCE00"], BE: ["#000000", "#FDDA24", "#EF3340"] };
/** Drawn, because Windows shows no flag emoji. */
function flag(code) {
  const upright = code === "BE";
  return STRIPES[code] && h("span", { class: "flag", role: "img", "aria-label": `Te koop in ${countryName(code)}`, title: countryName(code) },
    svg("svg", { viewBox: "0 0 30 20", "aria-hidden": "true" }, ...STRIPES[code].map((fill, i) => svg("rect", upright
      ? { x: i * 10, width: 10, height: 20, fill } : { y: (i * 20) / 3, width: 30, height: 20 / 3, fill }))));
}
const countryName = (code) => COUNTRY[code] || (code === "XX" ? "Overig land" : code);
const ROOF = { hefdak: "Hefdak", hoogdak: "Vast hoogdak", hoogdak_hefdak: "Hoogdak met hefdak", standaard: "Standaarddak" };
const GEAR = { automaat: "Automaat", handgeschakeld: "Handgeschakeld" };
const FUEL = { diesel: "Diesel", benzine: "Benzine", elektrisch: "Elektrisch", hybride: "Hybride" };
const EQUIPMENT = { toilet: "Toilet", shower: "Douche", heating: "Verwarming", solar: "Zonnepaneel" };
const STATE = { ok: "Gelezen", empty: "Niets gevonden", blocked: "Geblokkeerd", broken: "Storing", waiting: "Wacht op eerste volledige controle", off: "Uitgeschakeld" };

function ago(ts) {
  const min = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60));
  if (min < 1) return "zojuist";
  if (min < 60) return `${min} min geleden`;
  return min < 1440 ? `${Math.round(min / 60)} uur geleden` : `${plural(Math.round(min / 1440), "dag", "dagen")} geleden`;
}
function foundText(ts) {
  const day = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const days = Math.round((day(new Date()) - day(new Date(ts * 1000))) / 86400000);
  if (days <= 0) return "vandaag gevonden";
  if (days === 1) return "gisteren gevonden";
  return days < 14 ? `${days} dagen geleden gevonden` : `gevonden op ${date(ts)}`;
}

/* ----------------------------------------------------------- GitHub access */
/* On github.io the data comes from the `data` branch and config.json is written through the GitHub API.
   Anywhere else the page talks to server.py. Every project of one owner shares the github.io origin, so the
   token has its own storage key. */
const TOKEN_KEY = "buscamper_token";
const GH = {
  on: location.hostname.endsWith(".github.io"),
  owner: location.hostname.split(".")[0],
  repo: location.pathname.split("/")[1] || location.hostname,
  rejected: null, // a token GitHub refused; it stays stored until you replace or remove it
  get token() { return localStorage.getItem(TOKEN_KEY) || ""; },
  get expired() { return Boolean(this.token) && this.token === this.rejected; },
};
const readOnly = () => GH.on && (!GH.token || GH.expired);
const tokenHelp = () => (GH.expired
  ? "Je GitHub-token is verlopen of ingetrokken. Bekijken werkt nog wel, maar om iets te bewaren heb je een nieuw token nodig."
  : "Zonder token kun je alleen kijken. Sla een token op om iets te bewaren.");
const ghRepoUrl = () => `https://api.github.com/repos/${encodeURIComponent(GH.owner)}/${encodeURIComponent(GH.repo)}`;

async function ghFetch(path, { accept = "application/vnd.github+json", token = GH.token, ...options } = {}) {
  const res = await fetch(ghRepoUrl() + path, {
    cache: "no-store", ...options,
    headers: { Accept: accept, "X-GitHub-Api-Version": "2022-11-28", ...(options.body ? { "Content-Type": "application/json" } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
  });
  if (res.status === 401 && token && token === GH.token) { GH.rejected = token; notice(); }
  return res;
}
function ghError(res, what) {
  if (res.status === 401) return new Error("GitHub accepteert het token niet. Sla een nieuw token op bij Instellingen.");
  if (res.status === 403 || res.status === 429) return new Error("GitHub weigert dit. Het token mist rechten, of er waren te veel verzoeken.");
  if (res.status === 404) return new Error(`${what}. Controleer of het token toegang heeft tot ${GH.owner}/${GH.repo}.`);
  return new Error(`${what} (GitHub-fout ${res.status}).`);
}

/** Reads a JSON file from the data branch, or null when it does not exist. Without a working token it uses the public address. */
async function ghRead(path) {
  let res = null;
  if (!readOnly()) res = await ghFetch(`/contents/${path}?ref=data`, { accept: "application/vnd.github.raw+json" });
  if (!res || res.status === 401) res = await fetch(`https://raw.githubusercontent.com/${encodeURIComponent(GH.owner)}/${encodeURIComponent(GH.repo)}/data/${path}?t=${Date.now()}`, { cache: "no-store" });
  if (res.status === 404) return null;
  if (!res.ok) throw ghError(res, "De gegevens zijn niet te lezen");
  return res.json();
}

const toBase64 = (text) => btoa(Array.from(new TextEncoder().encode(text), (b) => String.fromCharCode(b)).join(""));
const fromBase64 = (b64) => new TextDecoder().decode(Uint8Array.from(atob(b64.replace(/\s/g, "")), (c) => c.charCodeAt(0)));

/** Applies `mutate` to the newest config.json and saves it. Reads again when someone else saved in between. */
async function ghWriteConfig(mutate) {
  for (let attempt = 1; ; attempt++) {
    const current = await ghFetch(`/contents/config.json?ref=data&t=${Date.now()}`);
    if (!current.ok && current.status !== 404) throw ghError(current, "De instellingen zijn niet te lezen");
    const file = current.ok ? await current.json() : null;
    const config = withDefaults(file ? JSON.parse(fromBase64(file.content)) : S.base);
    mutate(config);
    const saved = await ghFetch("/contents/config.json", {
      method: "PUT",
      body: JSON.stringify({
        message: "Update config from dashboard", branch: "data",
        content: toBase64(JSON.stringify(config, null, 2) + "\n"), ...(file ? { sha: file.sha } : {}),
      }),
    });
    if (saved.ok) return config;
    if (![409, 422].includes(saved.status) || attempt === 4) throw ghError(saved, "Opslaan is niet gelukt");
    await new Promise((done) => setTimeout(done, 300 * attempt));
  }
}

async function local(path, options) {
  let res;
  try { res = await fetch(path, { cache: "no-store", ...options }); } catch { throw new Error("De tracker op deze computer reageert niet. Start server.py opnieuw."); }
  if (!res.ok) throw Object.assign(new Error(`De tracker op deze computer gaf een fout (${res.status}).`), { status: res.status });
  return res;
}
async function localWriteConfig(mutate) {
  const state = await (await local("data/state.json")).json();
  const config = withDefaults(state.config);
  mutate(config);
  await local("api/config", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(config) });
  return config;
}

/* ------------------------------------------------------------------ state */
const NO_FILTERS = Object.fromEntries(Object.entries(Filters.DEFAULTS).map(([k, v]) => [k, Array.isArray(v) ? [] : typeof v === "boolean" ? false : null]));
const PAGE = 48;
const store = {
  get(key) { try { return JSON.parse(sessionStorage.getItem(key)); } catch { return null; } },
  set(key, value) { sessionStorage.setItem(key, JSON.stringify(value)); },
};
const S = {
  state: null, base: withDefaults(null), config: withDefaults(null), groups: [], raw: new Map(),
  filters: null, query: "", sort: localStorage.getItem("buscamper_sort") || "new",
  favoritesOnly: false, showSold: false, limit: PAGE, open: new Set(), refreshing: false, watchSince: 0,
};

function withDefaults(config) {
  const c = clone(config || {});
  return {
    ...c, interval: c.interval || "hour",
    limits: { year_from: 2020, price_to: 100000, countries: ["NL", "DE", "BE"], ...c.limits },
    defaults: Filters.upgrade({ ...clone(Filters.DEFAULTS), ...c.defaults }),
    favorites: c.favorites || [], pins: c.pins || [], edits: c.edits || {}, alerts: c.alerts ?? true,
  };
}

/* Changes show at once and are written one batch at a time; a failed batch is taken back. */
const pending = [];
let writing = false, configVersion = 0;

function showConfig() {
  const before = S.config.defaults;
  S.config = clone(S.base);
  for (const change of pending) change.mutate(S.config);
  if (!S.filters || sameFilters(S.filters, before)) S.filters = clone(S.config.defaults);
  buildGroups();
  render();
}
/** Saves a change to config.json. Resolves when it is stored; rejects with a Dutch message. */
function saveConfig(mutate) {
  if (readOnly()) return Promise.reject(new Error(tokenHelp()));
  const done = new Promise((resolve, reject) => pending.push({ mutate, resolve, reject }));
  showConfig();
  writePending();
  return done;
}
async function writePending() {
  if (writing) return;
  writing = true;
  while (pending.length) {
    const batch = [...pending];
    const mutateAll = (config) => batch.forEach((change) => change.mutate(config));
    let error = null;
    try { S.base = await (GH.on ? ghWriteConfig : localWriteConfig)(mutateAll); } catch (e) { error = e; }
    configVersion++;
    pending.splice(0, batch.length);
    showConfig();
    for (const change of batch) error ? change.reject(error) : change.resolve();
  }
  writing = false;
}
/** True when a change is impossible here; explains what to do. */
function needToken() {
  if (!readOnly()) return false;
  openSettings(tokenHelp());
  return true;
}
const save = (mutate, message) => saveConfig(mutate).then(() => message && toast(message), (e) => toast(e.message));

/* ---------------------------------------------------- groups of one vehicle */
const missing = (v) => v == null || v === "";
const SHARED = ["base", "converter", "year", "length_cm", "roof", "gear", "fuel", "beds", "seats", "power_hp", ...Object.keys(EQUIPMENT)];

/** Adverts of one vehicle complete each other: what one leaves out, another may state. */
function completed(ad, ads) {
  const out = { ...ad };
  for (const key of SHARED) {
    if (!missing(ad[key])) continue;
    const other = ads.find((o) => !missing(o[key]));
    if (other) { out[key] = other[key]; if (key === "length_cm") out.length_est = other.length_est; }
  }
  const stated = ad.length_est && ads.find((o) => o.length_cm && !o.length_est);
  if (stated) { out.length_cm = stated.length_cm; out.length_est = 0; }
  if (!out.brands?.length) out.brands = ads.find((o) => o.brands?.length)?.brands || [];
  return out;
}

function buildGroups() {
  const groups = new Map();
  S.raw = new Map();
  for (const raw of S.state?.listings || []) {
    S.raw.set(raw.id, raw);
    const key = raw.group || raw.id;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(Filters.apply(raw, S.config.edits));
  }
  const favorites = new Set(S.config.favorites), pins = new Set(S.config.pins);
  const starts = (S.state?.listings || []).map((l) => l.first_seen);
  const firstScan = starts.reduce((a, b) => Math.min(a, b), Infinity), now = Date.now() / 1000;
  S.groups = [...groups].map(([id, list]) => {
    const ads = list.map((ad) => completed(ad, list))
      .sort((a, b) => b.active - a.active || (a.price ?? Infinity) - (b.price ?? Infinity) || a.first_seen - b.first_seen);
    const found = Math.min(...ads.map((a) => a.first_seen));
    return {
      id, ads, found, sold: !ads[0].active, ids: ads.map((a) => a.id),
      favorite: ads.some((a) => favorites.has(a.id)), pinned: ads.some((a) => pins.has(a.id)),
      fresh: Boolean(ads[0].active) && found > now - 2 * 86400 && found > firstScan + 6 * 3600,
      text: Filters.fold(ads.flatMap((a) => [a.title, a.version, a.name, ...(a.brands || []), a.city, countryName(a.country), a.seller, a.excerpt, siteName(a.source)]).join(" ")),
    };
  });
}
const siteName = (key) => S.state?.sources?.find((s) => s.key === key)?.name || key;

/* ------------------------------------------------------- choosing and sorting */
const found = (group) => Filters.fold(S.query).split(/\s+/).every((word) => group.text.includes(word));
const candidates = (group, all = S.showSold) => (all ? group.ads : group.ads.filter((a) => a.active));
const fitting = (group, filters) => candidates(group).filter((ad) => Filters.matches(ad, filters));
const countWith = (filters) => S.groups.filter((g) => found(g) && fitting(g, filters).length).length;

const last = (v) => v ?? Infinity;
const SORT = {
  new: (a, b) => b.group.found - a.group.found,
  price: (a, b) => last(a.lead.price) - last(b.lead.price),
  "price-desc": (a, b) => (b.lead.price ?? -1) - (a.lead.price ?? -1),
  km: (a, b) => last(a.lead.mileage) - last(b.lead.mileage),
  year: (a, b) => (b.lead.year ?? 0) - (a.lead.year ?? 0),
  length: (a, b) => off540(a.lead) - off540(b.lead),
};
const off540 = (l) => (l.length_cm ? Math.abs(l.length_cm - 540) : Infinity);

/** The cards to show: favorites ignore the filters, so a saved van never disappears behind one. */
function visible() {
  const rows = [];
  for (const group of S.groups) {
    if (!found(group) || (S.favoritesOnly && !group.favorite)) continue;
    const shown = S.favoritesOnly ? group.ads : candidates(group);
    const lead = S.favoritesOnly ? shown[0] : fitting(group, S.filters)[0];
    if (lead) rows.push({ group, lead, others: shown.filter((a) => a !== lead) });
  }
  const sort = SORT[S.sort] || SORT.new;
  // Infinity - Infinity is NaN: treat two unknown values as equal.
  return rows.sort((a, b) => b.group.pinned - a.group.pinned || sort(a, b) || SORT.new(a, b));
}

/* ----------------------------------------------------------------- filters */
const digits = (text) => { const t = text.replace(/[\s.€]|km/gi, ""); return /^\d+$/.test(t) ? Number(t) : NaN; };
function parseMetres(text) {
  const n = Number(text.replace(/\s|m/gi, "").replace(",", "."));
  return n > 0 ? Math.round(n < 20 ? n * 100 : n) : NaN;
}
/** "Fiat > Hymer" becomes "Hymer op Fiat". */
function vanName(choice) {
  const { base, converter } = Filters.splitChoice(choice), unknown = base === Filters.UNKNOWN_VAN;
  if (!converter) return unknown ? "Basisbus onbekend" : base;
  if (converter === Filters.NO_CONVERTER) return unknown ? "Basisbus en campermerk onbekend" : `${base} zonder campermerk`;
  return unknown ? `${converter}, basisbus onbekend` : `${converter} op ${base}`;
}
const RANGES = [
  { label: "Prijs", unit: "€", from: "price_from", to: "price_to", parse: digits, show: (v) => nf.format(v), text: euro },
  { label: "Bouwjaar", from: "year_from", to: "year_to", parse: digits, show: String, text: String },
  { label: "Lengte", unit: "m", from: "length_from", to: "length_to", parse: parseMetres, show: metres, text: (v) => `${metres(v)}\u00a0m` },
  { label: "Kilometerstand", unit: "km", to: "km_to", parse: digits, show: (v) => nf.format(v), text: km },
];
const CHOICES = [
  { key: "brands", label: "Merk", hint: "Per bus waarop de camper is gebouwd. Klap een bus open voor de campermerken. Is de bus niet zeker, dan staat de camper bij ‘Basisbus onbekend’.", values: Filters.vanChoices, name: vanName, fold: 8 },
  { key: "roof", label: "Dak", options: Object.keys(ROOF), values: (l) => [l.roof], name: (v) => ROOF[v] || v },
  { key: "gear", label: "Versnellingsbak", options: Object.keys(GEAR), values: (l) => [l.gear], name: (v) => GEAR[v] || v },
  { key: "countries", label: "Land", options: Object.keys(COUNTRY), values: (l) => [l.country], name: (v) => countryName(v) },
  { key: "sources", label: "Website", values: (l) => [l.source], name: siteName, fold: 8 },
];
const MINIMUMS = [
  { key: "beds_from", label: "Slaapplaatsen", one: "slaapplaats", many: "slaapplaatsen", options: [2, 3, 4, 5] },
  { key: "seats_from", label: "Zitplaatsen", one: "zitplaats", many: "zitplaatsen", options: [2, 3, 4, 5, 6] },
];
const minimumText = (m, v) => `Minstens ${plural(v, m.one, m.many)}`;

function setFilters(change) {
  S.filters = { ...S.filters, ...change };
  S.limit = PAGE;
  S.favoritesOnly = false;
  store.set("buscamper_filters", S.filters);
  render();
}

function activeFilters() {
  const f = S.filters, out = [];
  for (const c of CHOICES) for (const v of f[c.key]) out.push({ text: c.name(v), without: { [c.key]: f[c.key].filter((x) => x !== v) } });
  for (const r of RANGES) {
    const from = r.from ? f[r.from] : null, to = f[r.to];
    if (from == null && to == null) continue;
    const text = from == null ? `tot en met ${r.text(to)}` : to == null ? `vanaf ${r.text(from)}` : from === to ? r.text(from) : `${r.text(from)} tot ${r.text(to)}`;
    out.push({ text: `${r.label} ${text}`, without: { ...(r.from ? { [r.from]: null } : {}), [r.to]: null } });
  }
  for (const [key, label] of Object.entries(EQUIPMENT)) if (f[key]) out.push({ text: label, without: { [key]: false } });
  for (const m of MINIMUMS) if (f[m.key] != null) out.push({ text: minimumText(m, f[m.key]), without: { [m.key]: null } });
  if (f.hide_unknown) out.push({ text: "Onbekende gegevens verborgen", without: { hide_unknown: false } });
  return out;
}

/** Builds the filter panel once. Returns a function that brings it up to date without losing focus. */
function mountFilters(panel) {
  const updates = [];
  const section = (label, ...children) => h("fieldset", { class: "filter" }, h("legend", null, label), ...children);

  function range(r) {
    const input = (key, name) => {
      const el = h("input", { type: "text", inputmode: r.parse === parseMetres ? "decimal" : "numeric", autocomplete: "off", "aria-label": `${r.label} ${name}`, placeholder: name });
      const show = () => { el.value = S.filters[key] == null ? "" : r.show(S.filters[key]); el.classList.toggle("on", S.filters[key] != null); };
      el.addEventListener("change", () => {
        const value = el.value.trim() ? r.parse(el.value) : null;
        if (Number.isNaN(value)) { toast(`Vul bij ${r.label.toLowerCase()} een getal in.`); show(); } else setFilters({ [key]: value });
      });
      updates.push(() => { if (document.activeElement !== el) show(); });
      el.addEventListener("blur", show);
      return h("label", { class: "input" }, el, r.unit && h("span", { "aria-hidden": "true" }, r.unit));
    };
    return section(r.label, h("div", { class: "pair" }, r.from && input(r.from, "vanaf"), input(r.to, r.from ? "tot" : "maximaal")));
  }

  function choice(c) {
    const box = h("div", { class: "checks" });
    const more = h("button", { type: "button", class: "text-button", onclick: () => { c.all = !c.all; render(); } });
    let drawn = "";
    updates.push((counts) => {
      const picked = S.filters[c.key], tally = counts[c.key];
      const known = c.options || [...new Set(S.groups.flatMap((g) => g.ads.flatMap(c.values)).filter(Boolean))]
        .sort((a, b) => c.name(a).localeCompare(c.name(b), "nl"));
      const all = [...new Set([...known, ...picked])];
      const shown = c.fold && !c.all ? all.filter((v, i) => i < c.fold || picked.includes(v)) : all;
      if (drawn !== JSON.stringify(shown.map(c.name))) {
        drawn = JSON.stringify(shown.map(c.name));
        box.replaceChildren(...shown.map((v) => h("label", { class: "check" },
          h("input", {
            type: "checkbox", value: v,
            onchange: (e) => setFilters({ [c.key]: e.target.checked ? [...S.filters[c.key], v] : S.filters[c.key].filter((x) => x !== v) }),
          }), h("span", null, c.name(v)), h("span", { class: "tally" }))));
      }
      for (const label of box.children) {
        const input = $("input", label);
        input.checked = picked.includes(input.value);
        $(".tally", label).textContent = nf.format(tally.get(input.value) || 0);
      }
      more.hidden = !c.fold || all.length <= c.fold;
      more.textContent = c.all ? "Toon minder" : `Toon alle ${all.length}`;
    });
    return section(c.label, c.hint && h("p", { class: "hint" }, c.hint), box, more);
  }

  /** The brand filter: vans, with the camper brands built on them underneath. */
  function vanTree(c) {
    const box = h("div", { class: "checks" }), opened = new Set(), long = new Set();
    const more = h("button", { type: "button", class: "text-button", onclick: () => { c.all = !c.all; render(); } });
    const isIn = (v, base) => Filters.splitChoice(v).base === base;
    let drawn = "";
    // A van stands for everything built on it, so it replaces the separate brands below it, and the other way round.
    const pick = (v, on) => {
      const { base, converter } = Filters.splitChoice(v);
      const rest = S.filters.brands.filter((x) => x !== v && !(on && (converter ? x === base : isIn(x, base))));
      setFilters({ brands: on ? [...rest, v] : rest });
    };
    const row = (v, text, toggle) => h("div", { class: toggle ? "van" : "van-brand" },
      h("label", { class: "check" }, h("input", { type: "checkbox", value: v, onchange: (e) => pick(v, e.target.checked) }),
        h("span", null, text), h("span", { class: "tally" })), toggle);
    const expander = (base, open) => h("button", {
      type: "button", class: "icon-button expand", "aria-expanded": String(open), "aria-label": `Campermerken: ${vanName(base)}`, "data-focus": `van ${base}`,
      onclick: () => { if (open) opened.delete(base); else opened.add(base); render(); $(`[data-focus="${CSS.escape(`van ${base}`)}"]`, box)?.focus({ preventScroll: true }); },
    }, icon("chevron"));
    updates.push((counts) => {
      const picked = S.filters.brands, tally = counts.brands, total = (v) => c.total.get(v) || 0;
      const last = (v) => [Filters.UNKNOWN_VAN, Filters.NO_CONVERTER].includes(Filters.splitChoice(v).converter ?? v);
      const order = (a, b) => last(a) - last(b) || total(b) - total(a) || a.localeCompare(b, "nl");
      const choices = [...new Set([...c.total.keys(), ...picked])];
      const bases = choices.filter((v) => !Filters.splitChoice(v).converter).sort(order);
      const shown = bases.filter((v, i) => c.all || i < c.fold || last(v) || picked.some((p) => isIn(p, v)));
      const rows = shown.map((base) => {
        const open = opened.has(base), brands = open ? choices.filter((v) => v !== base && isIn(v, base)).sort(order) : [];
        const some = long.has(base) ? brands : brands.filter((v, i) => i < 10 || picked.includes(v));
        return { base, open, some, hidden: brands.length - some.length };
      });
      if (drawn !== JSON.stringify(rows)) {
        drawn = JSON.stringify(rows);
        box.replaceChildren(...rows.flatMap(({ base, open, some, hidden }) => [
          row(base, vanName(base), expander(base, open)),
          ...some.map((v) => { const { converter } = Filters.splitChoice(v); return row(v, converter === Filters.NO_CONVERTER ? "Geen campermerk genoemd" : converter); }),
          hidden > 0 && h("button", { type: "button", class: "text-button van-brand", onclick: () => { long.add(base); render(); } }, `Nog ${plural(hidden, "merk", "merken")}`),
        ].filter(Boolean)));
      }
      for (const label of box.querySelectorAll(".check")) {
        const input = $("input", label);
        input.checked = picked.includes(input.value);
        input.indeterminate = !input.checked && picked.some((v) => v !== input.value && Filters.splitChoice(v).base === input.value);
        $(".tally", label).textContent = nf.format(tally.get(input.value) || 0);
      }
      more.hidden = !c.all && shown.length === bases.length || bases.length <= c.fold;
      more.textContent = c.all ? "Toon minder" : `Toon alle ${bases.length}`;
    });
    return section(c.label, h("p", { class: "hint" }, c.hint), box, more);
  }

  function toggle(key, label) {
    const input = h("input", { type: "checkbox", onchange: () => setFilters({ [key]: input.checked }) });
    updates.push(() => { input.checked = S.filters[key]; });
    return h("label", { class: "check" }, input, h("span", null, label));
  }

  function minimum(m) {
    const select = h("select", { onchange: () => setFilters({ [m.key]: select.value ? Number(select.value) : null }) },
      h("option", { value: "" }, "Maakt niet uit"), m.options.map((n) => h("option", { value: n }, `Minstens ${n}`)));
    updates.push(() => { select.value = S.filters[m.key] ?? ""; select.classList.toggle("on", S.filters[m.key] != null); });
    return h("label", { class: "field" }, h("span", null, m.label), select);
  }

  const reset = h("button", { type: "button", class: "button", onclick: () => setFilters(clone(S.config.defaults)) }, "Herstel beginfilters");
  const clear = h("button", { type: "button", class: "button", onclick: () => setFilters(clone(NO_FILTERS)) }, "Wis alle filters");
  const keep = h("button", {
    type: "button", class: "button",
    onclick: () => { if (!needToken()) { const filters = clone(S.filters); save((c) => { c.defaults = filters; }, "Bewaard als beginfilters."); } },
  }, "Bewaar als beginfilters");
  // aria-disabled keeps the keyboard focus where it is after a click.
  updates.push(() => {
    const standard = sameFilters(S.filters, S.config.defaults);
    for (const [button, off] of [[reset, standard], [keep, standard], [clear, sameFilters(S.filters, NO_FILTERS)]]) button.setAttribute("aria-disabled", off);
  });

  const [price, year, size, distance] = RANGES.map(range);
  const [brands, roof, gear, countries, sources] = CHOICES.map((c) => (c.key === "brands" ? vanTree(c) : choice(c)));
  panel.replaceChildren(
    h("div", { class: "filter-actions" }, reset, clear),
    brands, price, year, size, distance, roof,
    section("Uitrusting", h("div", { class: "checks" }, Object.entries(EQUIPMENT).map(([k, v]) => toggle(k, v)))),
    h("div", { class: "filter pair" }, MINIMUMS.map(minimum)),
    gear, countries, sources,
    h("div", { class: "filter" }, toggle("hide_unknown", "Advertenties met onbekende gegevens verbergen"),
      h("p", { class: "hint" }, "Staat dit uit, dan blijft een advertentie zichtbaar als een gegeven ontbreekt. Op de kaart staat dan bijvoorbeeld ‘lengte onbekend’.")),
    h("div", { class: "filter" }, keep, h("p", { class: "hint" }, "Hiermee opent de pagina voortaan. Meldingen gebruiken ze ook.")));
  return () => { const counts = tallies(); updates.forEach((update) => update(counts)); };
}

/** For every option: how many vans fit it together with the other filters. */
function tallies() {
  const counts = {};
  const searched = S.groups.filter(found);
  for (const c of CHOICES) {
    const tally = (counts[c.key] = new Map()), others = { ...S.filters, [c.key]: [] };
    for (const g of searched) for (const v of new Set(fitting(g, others).flatMap(c.values))) tally.set(v, (tally.get(v) || 0) + 1);
    if (c.key === "brands") {
      c.total = new Map();
      for (const g of S.groups) for (const v of new Set(g.ads.flatMap(c.values))) c.total.set(v, (c.total.get(v) || 0) + 1);
    }
  }
  return counts;
}

/* ------------------------------------------------------------------- cards */
function photo(listing, className) {
  const box = h("div", { class: className });
  const empty = () => box.replaceChildren(icon("van"), h("span", null, "Geen foto"));
  const url = httpsUrl(listing.image);
  if (url) box.append(h("img", { referrerpolicy: "no-referrer", loading: "lazy", decoding: "async", alt: "", onerror: empty, src: url }));
  else empty();
  return box;
}
function priceLine(l) {
  const drop = l.price != null && l.previous_price > l.price ? l.previous_price - l.price : 0;
  return h("p", { class: "price-line" },
    h("span", { class: l.price == null ? "price none" : "price" }, euro(l.price)),
    drop > 0 && h("s", null, h("span", { class: "sr-only" }, "eerder "), euro(l.previous_price)),
    drop > 0 && h("span", { class: "drop" }, `${euro(drop)} lager`));
}
const equipment = (l) => Object.entries(EQUIPMENT).filter(([key]) => l[key]).map(([, label]) => label);
const unknownFacts = (l) => Filters.unknowns(l, S.filters).filter((key) => key !== "price").map((key) => `${Filters.LABELS[key]} onbekend`);
const adPrice = (l) => `${euro(l.price)}${l.active ? "" : ", verkocht of verwijderd"}`;

function markButton(group, kind) {
  const on = kind === "favorites" ? group.favorite : group.pinned;
  const label = kind === "favorites" ? "Favoriet" : "Bovenaan vastzetten";
  return h("button", {
    type: "button", class: "icon-button mark", "aria-pressed": String(on), "aria-label": label, title: label,
    "data-focus": `${kind} ${group.id}`, onclick: () => toggleMark(group, kind, !on),
  }, icon(kind === "favorites" ? "heart" : "pin"));
}
function toggleMark(group, kind, on) {
  if (needToken()) return;
  save((config) => { config[kind] = [...new Set([...config[kind].filter((id) => !group.ids.includes(id)), ...(on ? group.ids : [])])]; });
}

function card({ group, lead: l, others }) {
  const url = httpsUrl(l.url), open = S.open.has(group.id);
  const show = () => openDetail(group.id, l.id);
  const main = [l.year, l.mileage != null && km(l.mileage), l.length_cm && length(l)].filter(Boolean);
  const extra = [ROOF[l.roof], l.beds && plural(l.beds, "slaapplaats", "slaapplaatsen"), l.seats && plural(l.seats, "zitplaats", "zitplaatsen"), GEAR[l.gear], ...equipment(l)].filter(Boolean);
  const unknown = [...unknownFacts(l), ...(l.camper_type === "unknown" ? ["soort camper onbekend"] : [])];
  const place = [l.city, countryName(l.country)].filter(Boolean).join(", ");
  const picture = photo(l, "photo");
  picture.addEventListener("click", show);
  return h("article", { class: group.sold ? "card sold" : "card" },
    picture,
    h("div", { class: "tags" }, flag(l.country), group.sold && h("span", { class: "tag" }, "Verkocht of verwijderd"), group.fresh && h("span", { class: "tag new" }, "Nieuw")),
    h("div", { class: "marks" }, markButton(group, "pins"), markButton(group, "favorites")),
    h("div", { class: "card-body" },
      h("h3", null, h("button", { type: "button", class: "title", "data-focus": `title ${group.id}`, onclick: show }, l.name || l.title)),
      l.name && l.name !== l.title && h("p", { class: "original", title: l.title }, l.title),
      priceLine(l),
      main.length > 0 && h("p", { class: "main-facts" }, main.map((text) => h("span", null, text))),
      extra.length > 0 && h("p", { class: "facts" }, capital(extra.map((text) => text.toLowerCase()).join(", "))),
      unknown.length > 0 && h("p", { class: "unknown" }, capital(unknown.join(", "))),
      h("p", { class: "origin" }, [place, siteName(l.source), foundText(group.found)].filter(Boolean).join(" · ")),
      h("div", { class: "card-actions" },
        url && link(url, { class: "button small", "aria-label": `Bekijk ${l.name || l.title} op ${siteName(l.source)}` }, "Bekijk advertentie", icon("open")),
        others.length > 0 && h("button", {
          type: "button", class: "text-button", "aria-expanded": String(open), "data-focus": `others ${group.id}`,
          onclick: () => { open ? S.open.delete(group.id) : S.open.add(group.id); renderResults(); },
        }, `Nog ${plural(others.length, "advertentie", "advertenties")}`)),
      open && others.length > 0 && h("ul", { class: "others" }, others.map(otherAd))));
}
const otherAd = (ad) => {
  const url = httpsUrl(ad.url), text = [h("span", null, siteName(ad.source)), h("span", null, adPrice(ad))];
  return h("li", null, url ? link(url, null, ...text) : h("div", null, ...text));
};

/* --------------------------------------------------------------- rendering */
let updateFilters = null;
let cards = new Map(); // group id -> {signature, element}: an unchanged card keeps its photo and focus

function render() {
  updateFilters ||= mountFilters($("#filter-panel"));
  updateFilters();
  const chips = activeFilters();
  $("#filter-count").textContent = chips.length || "";
  $("#chips").hidden = S.favoritesOnly || !chips.length;
  redraw($("#chips"), chips.map((chip, i) => h("button", {
    type: "button", class: "chip", "data-focus": `chip ${i}`, "aria-label": `Verwijder filter: ${chip.text}`, onclick: () => setFilters(chip.without),
  }, chip.text, icon("close"))));

  const favorites = S.groups.filter((g) => g.favorite).length;
  $("#favorite-count").textContent = favorites || "";
  $("#favorites").setAttribute("aria-pressed", S.favoritesOnly);
  $("#show-sold").closest("label").hidden = S.favoritesOnly;
  renderTop();
  renderResults();
}

/** Changes only the children that differ: replacing them all makes the browser lose its scroll position. */
function place(box, children) {
  const wanted = new Set(children);
  children.forEach((el, i) => {
    const now = box.childNodes[i];
    if (now === el) return;
    if (now && !wanted.has(now)) now.replaceWith(el); else box.insertBefore(el, now || null);
  });
  while (box.childNodes.length > children.length) box.lastChild.remove();
}

/** Redraws children and returns the keyboard focus to the same control, or to its neighbour. */
function redraw(box, children) {
  const active = box.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
  const index = active ? [...box.querySelectorAll("[data-focus]")].indexOf(document.activeElement) : -1;
  place(box, children);
  if (!active) return;
  const all = [...box.querySelectorAll("[data-focus]")];
  (all.find((el) => el.dataset.focus === active) || all[Math.min(index, all.length - 1)] || $("#results")).focus({ preventScroll: true });
}

function renderResults() {
  const box = $("#results");
  if (!S.state) return;
  box.setAttribute("aria-busy", "false");
  const rows = visible();
  $("#result-count").textContent = plural(rows.length, S.favoritesOnly ? "favoriet" : "buscamper", S.favoritesOnly ? "favorieten" : "buscampers");
  $("#sheet-done").textContent = `Toon ${plural(rows.length, "buscamper", "buscampers")}`;
  const shown = rows.slice(0, S.limit), kept = new Map();
  for (const row of shown) {
    const signature = JSON.stringify([row, S.open.has(row.group.id), unknownFacts(row.lead), foundText(row.group.found), siteName(row.lead.source)]);
    const before = cards.get(row.group.id);
    kept.set(row.group.id, before?.signature === signature ? before : { signature, element: card(row) });
  }
  cards = kept;
  const wanted = shown.length ? [...kept.values()].map((c) => c.element) : [emptyState()];
  if (wanted.length !== box.children.length || wanted.some((el, i) => el !== box.children[i])) redraw(box, wanted);
  $("#more").hidden = rows.length <= S.limit;
  $("#more").textContent = `Toon nog ${Math.min(PAGE, rows.length - S.limit)} van ${nf.format(rows.length - S.limit)}`;
  renderMarket(rows);
}

const message = (title, text, ...actions) => h("div", { class: "empty" }, icon("van"), h("h3", null, title), h("p", null, text), actions.length > 0 && h("div", { class: "actions" }, ...actions));
const button = (text, onclick, primary) => h("button", { type: "button", class: primary ? "button primary" : "button", "data-focus": text, onclick }, text);

function emptyState() {
  if (S.favoritesOnly) {
    return S.query ? message("Geen favorieten gevonden", `Geen favoriet past bij ‘${S.query}’.`, button("Wis zoekopdracht", clearSearch))
      : message("Nog geen favorieten", "Tik op het hart bij een buscamper om die hier te bewaren.", button("Toon alle buscampers", () => { S.favoritesOnly = false; render(); }));
  }
  if (!S.groups.length) return message("Nog geen advertenties", "Na de eerste controle van de websites staan de buscampers hier. Dat duurt een paar minuten.", button("Nu controleren", startRefresh, true));
  const options = activeFilters().map((f) => ({ ...f, count: countWith({ ...S.filters, ...f.without }) })).filter((f) => f.count).sort((a, b) => b.count - a.count).slice(0, 3);
  if (S.query) return message("Niets gevonden", `Geen buscamper past bij ‘${S.query}’ en je filters.`, button("Wis zoekopdracht", clearSearch), button("Wis alle filters", () => setFilters(clone(NO_FILTERS))));
  return message("Geen buscampers met deze filters", options.length ? "Haal een filter weg om meer te zien:" : "Haal meerdere filters weg om weer buscampers te zien.",
    ...options.map((f) => button(`${f.text} weg (${nf.format(f.count)})`, () => setFilters(f.without))), button("Wis alle filters", () => setFilters(clone(NO_FILTERS))));
}
function clearSearch() { S.query = $("#search").value = ""; render(); $("#search").focus(); }

function renderTop() {
  const refresh = $("#refresh");
  refresh.setAttribute("aria-disabled", S.refreshing);
  refresh.classList.toggle("busy", S.refreshing);
  $("span", refresh).textContent = S.refreshing ? "Bezig met controleren" : "Nu controleren";
  const sites = S.state?.sources || [], el = $("#sites");
  el.hidden = !S.state;
  if (!S.state) return;
  const ok = sites.filter((s) => s.state === "ok" || s.state === "empty").length;
  const count = (state) => sites.filter((s) => s.state === state).length;
  el.replaceChildren(
    h("strong", null, `${ok} van ${plural(sites.length, "website", "websites")} gelezen`),
    h("span", null, [count("blocked") && `${count("blocked")} geblokkeerd`, count("broken") && plural(count("broken"), "storing", "storingen"), count("waiting") && `${count("waiting")} nog niet gelezen`].filter(Boolean).join(", ") || "Geen storingen"),
    h("span", null, S.state.last_refresh ? `Gecontroleerd: ${ago(S.state.last_refresh)}` : "Nog niet gecontroleerd"));
}

/* ------------------------------------------------------------------ market */
function renderMarket(rows) {
  const prices = rows.filter((r) => r.lead.active && r.lead.price != null).map((r) => r.lead.price).sort((a, b) => a - b);
  const mid = prices.length / 2;
  const median = prices.length ? Math.round((prices[Math.floor(mid)] + prices[Math.ceil(mid) - 1]) / 2) : null;
  const stat = (label, value) => h("span", { class: "stat" }, h("span", null, label), h("strong", null, value));
  const stats = trend();
  const el = $("#market");
  el.hidden = !S.groups.length;
  el.replaceChildren(
    stat("Te koop", nf.format(rows.filter((r) => !r.group.sold).length)), stat("Mediaan", median ? euro(median) : "–"), stat("Laagste prijs", prices.length ? euro(prices[0]) : "–"),
    h("span", { class: "stat trend" }, h("span", null, "Prijstrend, alle advertenties"), stats.length > 1 ? sparkline(stats) : h("strong", null, "Volgt later")));
}
const trend = () => (S.state?.stats || []).filter((s) => s.median != null).map((s) => ({ x: s.ts, y: s.median, count: s.count, min: s.min }));

function sparkline(points) {
  const W = 120, H = 28, xs = points.map((p) => p.x), ys = points.map((p) => p.y);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const X = (v) => 3 + ((v - x0) / (x1 - x0 || 1)) * (W - 8), Y = (v) => (y1 === y0 ? H / 2 : H - 4 - ((v - y0) / (y1 - y0)) * (H - 8));
  const end = points.at(-1);
  return svg("svg", { class: "spark", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `Van ${euro(points[0].y)} naar ${euro(end.y)}` },
    svg("path", { class: "line", d: "M" + points.map((p) => `${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join("L") }),
    svg("circle", { class: "dot", cx: X(end.x), cy: Y(end.y), r: 3 }));
}

function openMarket() {
  const points = trend(), body = $("#market-body");
  if (points.length < 2) body.replaceChildren(h("p", null, "De trend verschijnt na de volgende controle van de websites."));
  else {
    const chart = h("div", { class: "chart" });
    body.replaceChildren(h("p", { class: "hint" }, "Mediaan van de vraagprijs bij elke controle, over alle verzamelde buscampers en zonder je filters."), chart,
      table(["Datum", "Aantal", "Mediaan", "Laagste"], [...points].reverse().map((p) => [date(p.x), nf.format(p.count ?? 0), euro(p.y), p.min == null ? "–" : euro(p.min)])));
    $("#market-dialog").showModal();
    lineChart(chart, points, { label: "Mediaan van de vraagprijs", tip: (p) => plural(p.count ?? 0, "buscamper", "buscampers") });
    return;
  }
  $("#market-dialog").showModal();
}
const table = (head, rows) => h("details", null, h("summary", null, "Toon als tabel"),
  h("div", { class: "table" }, h("table", null, h("thead", null, h("tr", null, head.map((t) => h("th", { scope: "col" }, t)))), h("tbody", null, rows.map((r) => h("tr", null, r.map((t) => h("td", null, t))))))));

/* ------------------------------------------------------------------- chart */
function ticks(min, max) {
  if (max - min < 1000) { min -= 1000; max += 1000; }
  const rough = (max - min) / 3, size = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * size).find((s) => s >= rough), out = [];
  for (let v = Math.max(0, Math.floor(min / step) * step); v < max + step; v += step) out.push(v);
  return out;
}

/** Price over time. Pointer, touch or arrow keys show one value; `step` keeps a price until the next change. */
function lineChart(box, points, { label, step = false, until = 0, tip = () => "" }) {
  const W = Math.max(280, box.clientWidth), H = 220, M = { l: 66, r: 12, t: 12, b: 28 };
  let x0 = points[0].x, x1 = Math.max(points.at(-1).x, until);
  if (x1 - x0 < 86400) { x0 -= 43200; x1 += 43200; }
  const marks = ticks(Math.min(...points.map((p) => p.y)), Math.max(...points.map((p) => p.y)));
  const X = (v) => M.l + ((v - x0) / (x1 - x0)) * (W - M.l - M.r);
  const Y = (v) => H - M.b - ((v - marks[0]) / (marks.at(-1) - marks[0])) * (H - M.t - M.b);
  let d = `M${X(points[0].x)},${Y(points[0].y)}`;
  for (const p of points.slice(1)) d += step ? `H${X(p.x)}V${Y(p.y)}` : `L${X(p.x)},${Y(p.y)}`;
  if (step) d += `H${X(x1)}`;
  const day = (ts) => new Date(ts * 1000).toLocaleDateString("nl-NL", { day: "numeric", month: "short" });
  const cross = svg("line", { class: "cross", y1: M.t, y2: H - M.b }), dot = svg("circle", { class: "dot", r: 5 });
  const hover = svg("g", { class: "hover" }, cross, dot);
  const read = h("p", { class: "readout", "aria-live": "polite" });
  let at = points.length - 1;
  const show = (i) => {
    at = Math.max(0, Math.min(points.length - 1, i));
    const p = points[at];
    for (const [el, k] of [[cross, "x1"], [cross, "x2"], [dot, "cx"]]) el.setAttribute(k, X(p.x));
    dot.setAttribute("cy", Y(p.y));
    read.replaceChildren(h("strong", null, euro(p.y)), ` ${[date(p.x), tip(p, at)].filter(Boolean).join(", ")}`);
  };
  const point = (e) => {
    const r = chart.getBoundingClientRect(), x = ((e.clientX - r.left) / r.width) * W;
    let best = 0;
    points.forEach((p, i) => { if (Math.abs(X(p.x) - x) < Math.abs(X(points[best].x) - x)) best = i; });
    show(best);
  };
  const chart = svg("svg", {
    viewBox: `0 0 ${W} ${H}`, role: "img", tabindex: 0, "aria-label": `${label}. Gebruik de pijltjestoetsen of open de tabel.`, onpointermove: point, onpointerdown: point,
    onkeydown: (e) => { const move = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (move) { e.preventDefault(); show(at + move); } },
  },
  marks.map((v) => [svg("line", { class: "grid", x1: M.l, x2: W - M.r, y1: Y(v), y2: Y(v) }), svg("text", { x: M.l - 8, y: Y(v) + 4, "text-anchor": "end" }, euro(v))]).flat(),
  [[x0, "start"], [(x0 + x1) / 2, "middle"], [x1, "end"]].map(([v, anchor]) => svg("text", { x: X(v), y: H - 8, "text-anchor": anchor }, day(v))),
  svg("path", { class: "line", d }),
  step && points.map((p, i) => svg("circle", { class: i && p.y < points[i - 1].y ? "dot drop-dot" : "dot", cx: X(p.x), cy: Y(p.y), r: 4 })),
  hover);
  box.replaceChildren(read, chart);
  show(at);
}

/* ------------------------------------------------------------------ detail */
function vanFact(l) {
  const on = Filters.vans(l);
  return l.base || (on.length === 1 ? `waarschijnlijk ${on[0]} (afgeleid uit model, motor of een andere site)` : on.length ? `onbekend, kan zijn: ${on.join(", ")}` : null);
}
function openDetail(groupId, adId) {
  const group = S.groups.find((g) => g.id === groupId);
  const l = group?.ads.find((a) => a.id === adId) || group?.ads[0];
  if (!l) return toast("Deze advertentie is er niet meer.");
  const url = httpsUrl(l.url), dialog = $("#detail");
  S.detail = group.id;
  const yesNo = (v) => (v == null ? null : v ? "Ja" : "Nee");
  const facts = [
    ["Campermerk", l.converter], ["Basisbus", vanFact(l)], ["Bouwjaar", l.year], ["Kilometerstand", l.mileage == null ? null : km(l.mileage)],
    ["Lengte", l.length_cm ? length(l) + (l.length_est ? " (geschat op basis van het model)" : "") : null], ["Dak", ROOF[l.roof]], ["Versnellingsbak", GEAR[l.gear]], ["Brandstof", FUEL[l.fuel]],
    ["Vermogen", l.power_hp && `${l.power_hp} pk`], ["Slaapplaatsen", l.beds], ["Zitplaatsen", l.seats],
    ...Object.entries(EQUIPMENT).map(([key, label]) => [label, yesNo(l[key])]),
    ["Plaats", [l.city, countryName(l.country)].filter(Boolean).join(", ")],
    ["Verkoper", [l.seller, { dealer: "bedrijf", private: "particulier" }[l.seller_type]].filter(Boolean).join(", ")],
    ["Gevonden", date(group.found)], !l.active && ["Laatst gezien", date(l.last_seen)],
  ].filter(Boolean);
  const edited = group.ids.some((id) => S.config.edits[id]);
  const chart = h("div", { class: "chart" }), editor = h("div", { class: "editor" });
  const edit = button("Gegevens aanpassen", () => { if (!needToken()) { editor.hidden = false; edit.hidden = true; $("input", editor).focus(); } });
  editor.hidden = true;
  editor.append(editorForm(group, l, () => { editor.hidden = true; edit.hidden = false; edit.focus(); }));

  $("#detail-title").textContent = l.name || l.title;
  $("#detail-body").replaceChildren(
    h("div", { class: "detail-top" }, photo(l, "photo big"),
      h("div", null, !l.active && h("p", { class: "tag" }, "Verkocht of verwijderd"), priceLine(l), h("p", { class: "original-full" }, l.title),
        url && link(url, { class: "button primary" }, `Bekijk op ${siteName(l.source)}`, icon("open")),
        group.ads.length > 1 && h("div", null, h("h3", null, "Ook te vinden op"), h("ul", { class: "others" }, group.ads.filter((a) => a !== l).map(otherAd))))),
    l.excerpt && h("section", null, h("h3", null, "Uit de advertentie"), h("p", { class: "excerpt" }, l.excerpt + (l.excerpt.length >= 240 ? "…" : ""))),
    h("section", null, h("h3", null, "Gegevens"),
      h("dl", { class: "fact-list" }, facts.map(([name, value]) => h("div", null, h("dt", null, name), h("dd", { class: missing(value) ? "none" : null }, missing(value) ? "Onbekend" : String(value))))),
      edited && h("p", { class: "hint" }, "Je hebt gegevens van deze buscamper aangepast."), edit, editor),
    h("section", null, h("h3", null, "Prijsverloop"), priceHistory(group, l, chart)));
  if (!dialog.open) dialog.showModal();
  $("#detail-body").scrollTop = 0;
  chart.dispatchEvent(new Event("draw"));
}

function priceHistory(group, current, chart) {
  const box = h("div"), rest = h("div");
  const draw = (ad) => {
    const points = (ad.price_history || []).filter((p) => p.price != null).map((p) => ({ x: p.ts, y: p.price }));
    chart.hidden = !points.length;
    if (!points.length) return rest.replaceChildren(h("p", { class: "hint" }, "Bij deze advertentie staat geen prijs."));
    const change = (p, i) => (i && p.y !== points[i - 1].y ? `${euro(Math.abs(p.y - points[i - 1].y))} ${p.y < points[i - 1].y ? "lager" : "hoger"}` : "");
    lineChart(chart, points, { label: "Prijsverloop", step: true, until: ad.last_seen || 0, tip: change });
    rest.replaceChildren(points.length < 2 ? h("p", { class: "hint" }, "De prijs is nog niet veranderd.")
      : table(["Datum", "Prijs", "Verschil"], points.map((p, i) => [date(p.x), euro(p.y), change(p, i) || "–"]).reverse()));
  };
  chart.addEventListener("draw", () => draw(current)); // drawn once the dialog has a width
  if (group.ads.length > 1) {
    const select = h("select", { onchange: () => draw(group.ads.find((a) => a.id === select.value)) },
      group.ads.map((a) => h("option", { value: a.id, selected: a === current }, `${siteName(a.source)}, ${adPrice(a)}`)));
    box.append(h("label", { class: "field" }, h("span", null, "Advertentie"), select));
  }
  box.append(chart, rest);
  return box;
}

/* ------------------------------------------------------------------ editor */
const ownNumber = (min, max, what) => (text) => {
  const n = digits(text);
  if (!(n >= min && n <= max)) throw new Error(`${what}: vul een getal in van ${min} tot ${nf.format(max)}.`);
  return n;
};
const FIELDS = [
  { key: "name", label: "Naam" }, { key: "base", label: "Merk van de bus" }, { key: "converter", label: "Merk van de ombouw" },
  { key: "year", label: "Bouwjaar", parse: ownNumber(1960, new Date().getFullYear() + 1, "Bouwjaar") },
  { key: "mileage", label: "Kilometerstand", parse: ownNumber(0, 1000000, "Kilometerstand"), show: (v) => nf.format(v) },
  { key: "length_cm", label: "Lengte in meters", show: metres, parse: (text) => { const cm = parseMetres(text); if (!(cm >= 350 && cm <= 1200)) throw new Error("Lengte: vul meters in, bijvoorbeeld 5,41."); return cm; } },
  { key: "roof", label: "Dak", options: ROOF }, { key: "gear", label: "Versnellingsbak", options: GEAR }, { key: "fuel", label: "Brandstof", options: FUEL },
  { key: "beds", label: "Slaapplaatsen", parse: ownNumber(0, 9, "Slaapplaatsen") }, { key: "seats", label: "Zitplaatsen", parse: ownNumber(1, 9, "Zitplaatsen") },
  ...Object.entries(EQUIPMENT).map(([key, label]) => ({ key, label, options: { 1: "Ja", 0: "Nee" }, parse: Number })),
];

/** Only changed fields are stored, for every advert of the vehicle. */
function editorForm(group, l, close) {
  const shown = (f) => (missing(l[f.key]) ? "" : f.show && !f.options ? f.show(l[f.key]) : String(l[f.key]));
  const start = Object.fromEntries(FIELDS.map((f) => [f.key, shown(f)]));
  const error = h("p", { class: "message", role: "alert" });
  const form = h("form", {
    novalidate: true,
    onsubmit: (e) => {
      e.preventDefault();
      const changes = {};
      try {
        for (const f of FIELDS) {
          const text = form.elements[f.key].value.trim();
          if (text !== start[f.key]) changes[f.key] = text ? (f.parse ? f.parse(text) : text) : f.parse ? null : "";
        }
      } catch (err) { error.textContent = err.message; return; }
      if (!Object.keys(changes).length) return close();
      const raws = group.ids.map((id) => [id, S.raw.get(id)]);
      finish(save((config) => {
        for (const [id, raw] of raws) {
          const edit = { ...config.edits[id], ...changes };
          for (const key of Object.keys(edit)) if (edit[key] === raw[key] && !(key === "length_cm" && raw.length_est)) delete edit[key];
          if (Object.keys(edit).length) config.edits[id] = edit; else delete config.edits[id];
        }
      }, "Gegevens aangepast."));
    },
  },
  h("p", { class: "hint" }, "Kloppen de gegevens uit de advertentie niet? Pas ze hier aan. Filters en meldingen gebruiken jouw versie."),
  h("div", { class: "editor-grid" }, FIELDS.map((f) => h("label", { class: "field" }, h("span", null, f.label),
    f.options ? h("select", { name: f.key }, h("option", { value: "" }, "Onbekend"), Object.entries(f.options).map(([v, text]) => h("option", { value: v, selected: v === start[f.key] }, text)))
      : h("input", { name: f.key, value: start[f.key], autocomplete: "off", inputmode: f.key === "length_cm" ? "decimal" : f.parse ? "numeric" : "text" })))),
  error,
  h("div", { class: "actions" }, h("button", { class: "button primary" }, "Opslaan"), button("Annuleren", () => { form.reset(); error.textContent = ""; close(); }),
    group.ids.some((id) => S.config.edits[id]) && button("Gegevens uit de advertentie herstellen", () =>
      finish(save((config) => { for (const id of group.ids) delete config.edits[id]; }, "Gegevens hersteld.")))));
  const finish = (saved) => { const again = () => { if ($("#detail").open && S.detail === group.id) openDetail(group.id, l.id); }; again(); saved.then(again); };
  return form;
}

/* ------------------------------------------------------- websites, settings */
function openSites() {
  const order = ["broken", "blocked", "ok", "empty", "waiting", "off"];
  const sites = [...(S.state?.sources || [])].sort((a, b) => order.indexOf(a.state) - order.indexOf(b.state) || a.name.localeCompare(b.name, "nl"));
  $("#sites-body").replaceChildren(
    h("p", { class: "hint" }, "Sommige websites weigeren automatische bezoeken. Open daar zelf de zoekpagina."),
    h("ul", { class: "site-list" }, sites.map((s) => {
      const url = httpsUrl(s.link);
      const reason = s.message || (s.state === "blocked" ? s.notes : "");
      return h("li", null,
        h("div", null, h("strong", null, s.name), h("span", { class: `state ${s.state}` }, s.state === "ok" ? plural(s.count ?? 0, "advertentie", "advertenties") : STATE[s.state] || "Onbekend")),
        reason && h("p", null, reason),
        h("p", { class: "hint" }, [(s.countries || []).map(countryName).join(", "), s.last_run ? `gecontroleerd: ${ago(s.last_run)}` : ""].filter(Boolean).join(" · ")),
        url && link(url, { class: s.state === "blocked" || s.state === "broken" ? "button small" : "plain-link" }, "Open zoekpagina", icon("open")));
    })));
  $("#sites-dialog").showModal();
}

function renderToken(note) {
  $("#token-settings").hidden = !GH.on;
  $("#token-repo").textContent = GH.repo;
  $("#token-state").textContent = GH.expired ? tokenHelp() : GH.token ? "Op dit apparaat is een token opgeslagen. Je kunt alles aanpassen." : note || "Je kunt nu alleen kijken. Met een token bewaar je favorieten, filters en instellingen.";
  $("#token-remove").hidden = !GH.token;
  $("#token-form").elements.token.placeholder = GH.token ? "Vul een nieuw token in om het te vervangen" : "github_pat_…";
}
function openSettings(note) {
  const form = $("#search-settings").elements, { limits, interval } = S.config;
  renderToken(typeof note === "string" ? note : "");
  $("#token-form").reset();
  form.interval.value = interval;
  form.year_from.value = limits.year_from ?? "";
  form.price_to.value = limits.price_to == null ? "" : nf.format(limits.price_to);
  for (const box of form.countries) box.checked = limits.countries.includes(box.value);
  $("#alerts-on").checked = S.config.alerts;
  for (const id of ["#token-message", "#search-message", "#alerts-message"]) $(id).textContent = "";
  for (const dialog of document.querySelectorAll("dialog[open]")) dialog.close();
  $("#settings-dialog").showModal();
}

$("#token-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = e.target.elements.token, token = input.value.trim(), out = $("#token-message");
  if (!/^[\w-]{20,}$/.test(token)) { out.textContent = "Plak een volledig GitHub-token."; return input.focus(); }
  out.textContent = "Token controleren…";
  try {
    const res = await ghFetch("", { token });
    if (!res.ok) throw ghError(res, "Deze opslagplaats is niet gevonden");
  } catch (err) { out.textContent = err instanceof TypeError ? "GitHub is niet bereikbaar. Probeer het opnieuw." : err.message; return; }
  localStorage.setItem(TOKEN_KEY, token);
  input.value = "";
  renderToken();
  out.textContent = "Token opgeslagen op dit apparaat.";
  load();
});
$("#token-remove").addEventListener("click", () => {
  localStorage.removeItem(TOKEN_KEY);
  renderToken();
  notice();
  $("#token-message").textContent = "Token verwijderd van dit apparaat.";
});
$("#search-settings").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target.elements, out = $("#search-message");
  const year = digits(f.year_from.value), price = digits(f.price_to.value), countries = [...f.countries].filter((b) => b.checked).map((b) => b.value);
  if (!(year >= 1960 && year <= new Date().getFullYear() + 1)) { out.textContent = "Vul een geldig bouwjaar in, bijvoorbeeld 2020."; return f.year_from.focus(); }
  if (!(price >= 1000)) { out.textContent = "Vul een maximumprijs in van minstens € 1.000."; return f.price_to.focus(); }
  if (!countries.length) { out.textContent = "Kies minstens één land."; return f.countries[0].focus(); }
  if (readOnly()) { out.textContent = tokenHelp(); return; }
  const interval = f.interval.value;
  out.textContent = "Opslaan…";
  try {
    await saveConfig((c) => { c.interval = interval; c.limits = { ...c.limits, year_from: year, price_to: price, countries }; });
    out.textContent = "Opgeslagen. Dit geldt vanaf de volgende controle.";
  } catch (err) { out.textContent = err.message; }
});

$("#alerts-on").addEventListener("change", async (e) => {
  const on = e.target.checked, out = $("#alerts-message");
  out.textContent = "Opslaan…";
  try {
    await saveConfig((c) => { c.alerts = on; });
    out.textContent = on ? "Meldingen staan aan." : "Meldingen staan uit.";
  } catch (err) { out.textContent = err.message; }
  e.target.checked = S.config.alerts;
});

/* ------------------------------------------------------- loading, refreshing */
let timer = 0, loading = null;

async function isRefreshing() {
  if (!GH.on) return (await (await local("api/status")).json()).refreshing === true;
  if (!S.watchSince || readOnly()) return false;
  const age = Date.now() - S.watchSince;
  if (age < 20000) return true; // GitHub needs a moment to list a new run
  if (age < 20 * 60000) {
    for (const status of ["in_progress", "queued"]) {
      const res = await ghFetch(`/actions/workflows/collect.yml/runs?status=${status}&per_page=1`);
      if (res.ok && (await res.json()).total_count) return true;
    }
  }
  S.watchSince = 0;
  return false;
}

/** Reads everything again. Calls during a load share its result. */
function load() {
  return (loading ||= loadNow().finally(() => { loading = null; schedule(); }));
}
async function loadNow() {
  const version = configVersion;
  try {
    let state, config;
    if (GH.on) {
      [state, config] = await Promise.all([ghRead("state.json"), ghRead("config.json")]);
    } else {
      state = await (await local("data/state.json").catch((e) => { if (e.status === 404) return { json: () => null }; throw e; })).json();
    }
    const was = S.refreshing;
    S.refreshing = await isRefreshing().catch(() => false);
    const first = !S.state, changed = first || state?.generated !== S.state.generated;
    S.state = { sources: [], stats: [], ...state, listings: (state?.listings || []).filter((l) => l && typeof l.id === "string") };
    // A read that started before a save finished holds older settings.
    if (version === configVersion && !writing) S.base = withDefaults(config || state?.config);
    if (first) S.filters = Filters.upgrade({ ...clone(S.base.defaults), ...store.get("buscamper_filters") });
    if (first) S.config.defaults = S.base.defaults;
    notice();
    showConfig();
    if (was && !S.refreshing && changed) toast("De advertenties zijn bijgewerkt.");
    if (first) openFromHash();
  } catch (error) {
    console.error(error);
    const text = error instanceof TypeError ? "Er is geen verbinding. Controleer je internet en probeer het opnieuw." : error.message;
    if (S.state) notice(`Bijwerken lukt niet. ${text}`);
    else {
      $("#results").setAttribute("aria-busy", "false");
      $("#results").replaceChildren(message("De advertenties laden niet", text, button("Opnieuw proberen", () => { skeleton(); load(); }, true), GH.on && button("Instellingen", openSettings)));
    }
  }
}
/** Shows a problem above the results. Without one, only an expired token is worth a notice. */
function notice(problem) {
  const el = $("#notice"), text = problem || (GH.on && GH.expired ? tokenHelp() : "");
  el.hidden = !text;
  if (el.dataset.text === text) return; // the same notice again: keep the focus and do not announce it twice
  el.dataset.text = text;
  el.replaceChildren(...(text ? [text, problem
    ? h("button", { type: "button", class: "text-button", onclick: load }, "Opnieuw proberen")
    : h("button", { type: "button", class: "text-button", onclick: () => openSettings() }, "Nieuw token opslaan")] : []));
}
function schedule() {
  clearTimeout(timer);
  if (!document.hidden) timer = setTimeout(load, S.refreshing ? (GH.on ? 15000 : 3000) : GH.on ? 300000 : 60000);
}
async function startRefresh() {
  if (S.refreshing || needToken()) return;
  S.refreshing = true;
  renderTop();
  try {
    if (GH.on) {
      const res = await ghFetch("/actions/workflows/collect.yml/dispatches", { method: "POST", body: JSON.stringify({ ref: "main" }) });
      if (!res.ok) throw ghError(res, "De controle start niet");
      S.watchSince = Date.now();
    } else await local("api/refresh", { method: "POST" });
    toast("De websites worden gecontroleerd. Dat duurt een paar minuten.");
    schedule();
  } catch (error) {
    S.refreshing = false;
    renderTop();
    toast(error instanceof TypeError ? "GitHub is niet bereikbaar. Probeer het opnieuw." : error.message);
  }
}

/** A newer published page needs a reload, but never at the cost of an open dialog. */
async function checkVersion() {
  try {
    const res = await fetch("./", { method: "HEAD", cache: "no-cache" });
    const newer = Date.parse(res.headers.get("Last-Modified")) > Date.parse(document.lastModified);
    if (GH.on && res.ok && newer && !$("dialog[open]") && !pending.length) location.reload();
  } catch { /* offline: keep this page */ }
}

/** Opens one advert from a link such as ./#advertentie=<id>. */
function openFromHash() {
  const id = new URLSearchParams(location.hash.slice(1)).get("advertentie");
  const group = id && S.groups.find((g) => g.ids.includes(id));
  if (!id) return;
  history.replaceState(null, "", location.pathname + location.search);
  if (group) openDetail(group.id, id); else toast("Deze advertentie is er niet meer.");
}

/* ------------------------------------------------------------------- toast */
let toastTimer = 0;
function toast(text) {
  const el = $("#toast");
  el.textContent = text;
  if (el.hidePopover) { if (el.matches(":popover-open")) el.hidePopover(); el.showPopover(); } // above an open dialog
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.classList.remove("show"); el.hidePopover?.(); }, 5000);
}

/* ------------------------------------------------------------------ events */
function skeleton() {
  $("#results").setAttribute("aria-busy", "true");
  $("#results").replaceChildren(h("p", { class: "sr-only" }, "Advertenties laden"), ...Array.from({ length: 6 }, () => h("div", { class: "card skeleton", "aria-hidden": "true" }, h("div", { class: "photo" }), h("div", { class: "card-body" }, h("i"), h("i"), h("i")))));
}
let searchTimer = 0;
$("#search").addEventListener("input", (e) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { S.query = e.target.value.trim(); S.limit = PAGE; if (S.state) render(); }, 150);
});
$("#sort").value = S.sort = SORT[S.sort] ? S.sort : "new";
$("#sort").addEventListener("change", (e) => { S.sort = e.target.value; localStorage.setItem("buscamper_sort", S.sort); renderResults(); });
$("#show-sold").addEventListener("change", (e) => { S.showSold = e.target.checked; if (S.state) render(); });
$("#favorites").addEventListener("click", () => { S.favoritesOnly = !S.favoritesOnly; S.limit = PAGE; if (S.state) render(); });
$("#refresh").addEventListener("click", startRefresh);
$("#settings").addEventListener("click", () => openSettings());
$("#sites").addEventListener("click", openSites);
$("#market").addEventListener("click", openMarket);
$("#open-filters").addEventListener("click", () => $("#filter-sheet").showModal());
$("#more").addEventListener("click", () => {
  const next = $("#results").children.length;
  S.limit += PAGE;
  renderResults();
  $(".title", $("#results").children[next])?.focus({ preventScroll: true });
});
for (const dialog of document.querySelectorAll("dialog")) {
  let pressed = false; // selecting text and letting go outside must not close it
  dialog.addEventListener("pointerdown", (e) => { pressed = e.target === dialog; });
  dialog.addEventListener("click", (e) => { if ((e.target === dialog && pressed) || e.target.closest("[data-close]")) dialog.close(); });
}
document.addEventListener("click", (e) => { if (e.target.closest?.('[aria-disabled="true"]')) { e.preventDefault(); e.stopPropagation(); } }, true);
window.addEventListener("hashchange", () => S.state && openFromHash());

const narrow = matchMedia("(max-width: 899px)");
function placeFilters() {
  (narrow.matches ? $("#filter-sheet-body") : $("#filter-side")).append($("#filter-panel"));
  if (!narrow.matches && $("#filter-sheet").open) $("#filter-sheet").close();
}
narrow.addEventListener("change", placeFilters);
placeFilters();

let hiddenSince = 0;
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { hiddenSince = Date.now(); clearTimeout(timer); return; }
  if (Date.now() - hiddenSince > 60000) load().then(checkVersion); else schedule();
});

/* The iPhone home-screen app has no pull to refresh of its own. */
if (navigator.standalone === true) {
  const badge = $("#pull");
  let start = null, pulling = false;
  const show = (distance) => { badge.style.setProperty("--pull", `${distance}px`); badge.classList.toggle("ready", distance >= 60); };
  const stop = () => { start = null; pulling = false; show(0); };
  document.addEventListener("touchstart", (e) => {
    const t = e.touches[0];
    start = e.touches.length === 1 && window.scrollY < 1 && !$("dialog[open]") ? { x: t.clientX, y: t.clientY } : null;
  }, { passive: true });
  document.addEventListener("touchmove", (e) => {
    if (!start) return;
    const dx = e.touches[0].clientX - start.x, dy = e.touches[0].clientY - start.y;
    if (!pulling) {
      if (Math.max(Math.abs(dx), Math.abs(dy)) < 5) return;
      if (dy <= Math.abs(dx)) return stop();
      pulling = true;
    }
    if (e.cancelable) e.preventDefault();
    show(Math.min(Math.max(dy / 2, 0), 88));
  }, { passive: false });
  document.addEventListener("touchend", () => {
    const go = pulling && badge.classList.contains("ready");
    stop();
    if (go) { badge.classList.add("busy"); load().then(checkVersion).finally(() => badge.classList.remove("busy")); }
  });
  document.addEventListener("touchcancel", stop);
}

setInterval(() => { if (S.state && !document.hidden) renderTop(); }, 60000);
skeleton();
load();
