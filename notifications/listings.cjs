"use strict";

// Decides which adverts deserve an alert and writes the Dutch texts. No network access.
const { createHash } = require("node:crypto");
const Filters = require("../static/filters.js");

const MAX_INDIVIDUAL = 3;
const DAY = 86400;
const WEEK = 7 * DAY;
const COUNTRIES = { NL: "Nederland", DE: "Duitsland", BE: "België" };
const whole = new Intl.NumberFormat("nl-NL", { maximumFractionDigits: 0 });
const metres = new Intl.NumberFormat("nl-NL", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const isRecord = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
const isTimestamp = (value) => Number.isFinite(value) && value > 0;
const isActive = (ad) => ad.active === 1 || ad.active === true;
const groupOf = (ad) => (typeof ad.group === "string" && ad.group) || ad.id;
const compareIds = (a, b) => a < b ? -1 : a > b ? 1 : 0;
const timestamps = (value) => isRecord(value) ? Object.entries(value).filter(([, ts]) => isTimestamp(ts)) : [];

function plainText(value, limit) {
  if (typeof value !== "string") return "";
  const clean = value.replace(/\s+/gu, " ")
    .replace(/[\p{Cc}\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/gu, "").trim();
  const characters = Array.from(clean);
  return characters.length <= limit ? clean : characters.slice(0, limit - 1).join("").trimEnd() + "…";
}

function adUrl(value) {
  if (typeof value !== "string" || value.length > 1500 || !/^https:\/\//i.test(value) || /[\s\p{Cc}\\]/u.test(value)) return "";
  try {
    const url = new URL(value);
    return !url.username && !url.password && url.href.length <= 1500 ? url.href : "";
  } catch {
    return "";
  }
}

const hash = (value) => createHash("sha256").update(value).digest("hex").slice(0, 16);
const tag = (prefix, ids) =>
  prefix + createHash("sha256").update(JSON.stringify(ids)).digest("hex").slice(0, 24);

const displayName = (ad, limit) => plainText(ad.name, limit) || plainText(ad.title, limit) || "Buscamper";

function place(ad) {
  const country = Object.hasOwn(COUNTRIES, ad.country) ? COUNTRIES[ad.country] : plainText(ad.country, 20);
  return [plainText(ad.city, 32), country].filter(Boolean).join(", ") || "plaats onbekend";
}

function listingMessage(ad) {
  const length = Number.isFinite(ad.length_cm) && ad.length_cm > 0
    ? `${ad.length_est ? "≈ " : ""}${metres.format(ad.length_cm / 100)} m` : "lengte onbekend";
  return {
    title: displayName(ad, 64),
    body: [
      Number.isFinite(ad.price) && ad.price > 0 ? `€ ${whole.format(ad.price)}` : "prijs onbekend",
      Number.isFinite(ad.mileage) && ad.mileage >= 0 ? `${whole.format(ad.mileage)} km` : "km-stand onbekend",
      length,
      place(ad),
    ].join(" · "),
    url: adUrl(ad.url) || "./",
    tag: tag("listing-", [ad.id]),
  };
}

const filterPrint = (filters) => hash(JSON.stringify(Object.keys(filters).sort().map((key) => [key, filters[key]])));

/**
 * Compares the newest state.json with the checkpoint of the previous check.
 *
 * The checkpoint is public and stays small:
 *   sources  {key: ts}    when a site first gave a result. What it showed up to then is its baseline: never an alert.
 *   alerted  {hash: ts}   adverts that were dealt with, by hashed id, with their first_seen. Dropped after a week.
 *   filters  hash         to notice that the starting filters changed.
 * Without a checkpoint (just paired) every site is new, so everything in this state.json is baseline. That includes
 * adverts from a scan that was running during pairing. The phone's clock plays no part.
 *
 * An advert can alert during its first week, also when a fact that was read later makes it match.
 * Adverts that only match because the filters changed, or that came in while alerts were off, are marked silently.
 *
 * Returns {messages: [{message, marks}], checkpoint}. Add the marks of each accepted message to checkpoint.alerted.
 */
function planAlerts(state, config, previous) {
  if (!isRecord(state) || !isTimestamp(state.generated) || !Array.isArray(state.listings)) {
    throw new TypeError("Expected an exported state with listings");
  }
  const now = state.generated;
  const through = isTimestamp(previous?.through) ? previous.through : 0;
  const ads = state.listings.filter((ad) => isRecord(ad) && typeof ad.id === "string" && ad.id &&
    isTimestamp(ad.first_seen) && ad.first_seen <= now);

  const baselines = new Map(timestamps(previous?.sources));
  const working = (Array.isArray(state.sources) ? state.sources : [])
    .filter((source) => source?.state === "ok" || source?.state === "empty").map((source) => source.key);
  for (const key of [...working, ...ads.map((ad) => ad.source)]) {
    if (typeof key === "string" && key && !baselines.has(key)) baselines.set(key, now);
  }
  const alerted = new Map(timestamps(previous?.alerted).filter(([, ts]) => ts > now - WEEK));

  const isBaseline = (ad) => {
    const start = baselines.get(ad.source) ?? now;
    // The first scan of a site may read only its newest pages. Older adverts that the next full scan finds are not new.
    return ad.first_seen <= start ||
      (isTimestamp(ad.listed_at) && ad.listed_at < start - DAY && ad.first_seen <= start + 2 * DAY);
  };
  const groups = new Map();
  for (const ad of ads) groups.set(groupOf(ad), [...(groups.get(groupOf(ad)) || []), ad]);

  const filters = isRecord(config?.defaults) ? Filters.upgrade(config.defaults) : Filters.DEFAULTS;
  const edits = isRecord(config?.edits) ? config.edits : {};
  const print = filterPrint(filters);
  const filtersChanged = typeof previous?.filters === "string" && previous.filters !== print;
  const marksOf = (members) => members.map((ad) => [hash(ad.id), Math.ceil(ad.first_seen)]);

  const selected = [];
  for (const members of groups.values()) {
    if (members.some((ad) => isBaseline(ad) || ad.first_seen <= now - WEEK || alerted.has(hash(ad.id)))) continue;
    const matching = members.filter(isActive).map((ad) => Filters.apply(ad, edits)).filter((ad) => Filters.matches(ad, filters));
    if (!matching.length) continue;
    const marks = marksOf(members);
    if (config?.alerts === false || (filtersChanged && members.some((ad) => ad.first_seen <= through))) {
      for (const [id, ts] of marks) alerted.set(id, ts);
      continue;
    }
    // Prefer an advert that can be opened, then the lowest known price.
    const price = (ad) => ad.price > 0 ? ad.price : Number.MAX_VALUE;
    const [best] = matching.sort((a, b) => (adUrl(a.url) ? 0 : 1) - (adUrl(b.url) ? 0 : 1) || price(a) - price(b) || compareIds(a.id, b.id));
    selected.push({ ad: best, marks });
  }
  selected.sort((a, b) => b.ad.first_seen - a.ad.first_seen || compareIds(a.ad.id, b.ad.id));

  const messages = selected.length <= MAX_INDIVIDUAL
    ? selected.map(({ ad, marks }) => ({ message: listingMessage(ad), marks }))
    : [{
      message: {
        title: `${selected.length} nieuwe buscampers`,
        body: `${selected.slice(0, 2).map(({ ad }) => displayName(ad, 36)).join(" · ")} · en ${selected.length - 2} andere`,
        url: "./",
        tag: tag("listings-", selected.map(({ ad }) => ad.id)),
      },
      marks: selected.flatMap(({ marks }) => marks),
    }];
  return {
    messages,
    checkpoint: { through: now, filters: print, sources: Object.fromEntries(baselines), alerted: Object.fromEntries(alerted) },
  };
}

module.exports = { planAlerts };
