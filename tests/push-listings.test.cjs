"use strict";

const assert = require("node:assert/strict");
const { test } = require("node:test");
const { planAlerts } = require("../notifications/listings.cjs");

const SINCE = 1_800_000_000;
const DEFAULTS = {
  year_from: 2022, year_to: null, length_from: 530, length_to: 550, km_to: 75000, price_from: null, price_to: 100000,
  brands: ["Fiat", "Hymer"], countries: [], sources: [], roof: [], gear: [], toilet: false, shower: false,
  heating: false, solar: false, beds_from: null, seats_from: null, hide_unknown: false,
};
const config = (fields = {}) => ({ alerts: true, edits: {}, defaults: { ...DEFAULTS, ...fields } });
const ad = (id, fields = {}) => ({
  id, group: id, source: "marktplaats", active: 1, first_seen: SINCE + 10, last_seen: SINCE + 10,
  name: "Hymer Free 540", title: "Hymer Free 540 automaat", url: `https://example.com/${id}`,
  price: 62500, mileage: 45000, year: 2023, length_cm: 541, length_est: 0, city: "Utrecht", country: "NL",
  brands: ["Fiat", "Hymer"], roof: "", gear: "", fuel: "diesel", camper_type: "bus",
  toilet: null, shower: null, heating: null, solar: null, beds: null, seats: null, ...fields,
});
const OLD = ad("old", { first_seen: SINCE - 1000 });
const PREVIOUS = { id: "phone", through: SINCE, sources: { marktplaats: SINCE - 500 }, alerted: {} };
const plan = (ads, { cfg = config(), previous = PREVIOUS, generated = SINCE + 100, ...state } = {}) =>
  planAlerts({ generated, listings: [OLD, ...ads], ...state }, cfg, previous);
const build = (ads, cfg) => plan(ads, { cfg }).messages.map(({ message }) => message);
/** The checkpoint after every message was accepted. */
const accept = ({ messages, checkpoint }) =>
  ({ ...checkpoint, alerted: { ...checkpoint.alerted, ...Object.fromEntries(messages.flatMap(({ marks }) => marks)) } });
const urls = (messages) => messages.map((m) => m.url.split("/").pop());

test("names the facts in Dutch and links to the advert", () => {
  const [message] = build([ad("a")]);
  assert.deepEqual(message, {
    title: "Hymer Free 540", body: "€ 62.500 · 45.000 km · 5,41 m · Utrecht, Nederland",
    url: "https://example.com/a", tag: message.tag,
  });
  assert.match(message.tag, /^listing-[0-9a-f]{24}$/);
  assert.equal(build([ad("a")])[0].tag, message.tag);
});

test("says which facts are missing and marks an estimated length", () => {
  const empty = ad("a", { price: null, mileage: null, length_cm: null, city: "", country: "" });
  assert.equal(build([empty])[0].body, "prijs onbekend · km-stand onbekend · lengte onbekend · plaats onbekend");
  assert.match(build([ad("a", { length_est: 1 })])[0].body, /≈ 5,41 m/);
  assert.match(build([ad("a", { city: "", country: "BE" })])[0].body, / · België$/);
});

test("only alerts for adverts that match the saved filters", () => {
  const ads = [ad("long", { length_cm: 599 }), ad("dear", { price: 110000 }), ad("worn", { mileage: 90000 }),
    ad("aged", { year: 2021 }), ad("vw", { brands: ["Volkswagen"] }), ad("good")];
  assert.deepEqual(urls(build(ads)), ["good"]);
  assert.deepEqual(urls(build([ad("x", { length_cm: null })], config({ hide_unknown: true }))), []);
});

test("applies manual corrections before filtering", () => {
  const cfg = config();
  cfg.edits = { a: { length_cm: 599 }, b: { length_cm: 540 } };
  const messages = build([ad("a"), ad("b", { length_cm: 636 })], cfg);
  assert.deepEqual(urls(messages), ["b"]);
  assert.match(messages[0].body, /5,40 m/);
});

test("skips inactive adverts, old adverts and adverts newer than the export", () => {
  assert.deepEqual(build([ad("gone", { active: 0 }), ad("edge", { first_seen: SINCE - 500 }), ad("later", { first_seen: SINCE + 101 })]), []);
});

test("one alert per vehicle, and none when the vehicle was known already", () => {
  const twins = [ad("a", { price: 63000 }), ad("b", { group: "a", price: 62000 })];
  assert.deepEqual(urls(build(twins)), ["b"]);
  assert.deepEqual(build([ad("c", { group: "old" })]), []);
  assert.deepEqual(build([ad("was", { first_seen: SINCE - 501, active: 0 }), ad("d", { group: "was" })]), []);
});

test("the first check after pairing is only a baseline, whatever it contains", () => {
  const first = plan([ad("a"), ad("b", { source: "nieuw" })], { previous: null });
  assert.deepEqual(first.messages, []);
  assert.deepEqual(first.checkpoint.sources, { marktplaats: SINCE + 100, nieuw: SINCE + 100 });
  // A scan that began before pairing and ended after it is part of that first check.
  const second = plan([ad("a"), ad("c", { first_seen: SINCE + 150 })], { previous: accept(first), generated: SINCE + 200 });
  assert.deepEqual(urls(second.messages.map((m) => m.message)), ["c"]);
});

test("a site that works for the first time gives no alerts until its next new advert", () => {
  const stock = Array.from({ length: 120 }, (_, i) => ad(`s${i}`, { source: "nieuw" }));
  const first = plan([...stock, ad("a")]);
  assert.deepEqual(urls(first.messages.map((m) => m.message)), ["a"]);
  const second = plan([...stock, ad("a"), ad("n", { source: "nieuw", first_seen: SINCE + 150 })], { previous: accept(first), generated: SINCE + 200 });
  assert.deepEqual(urls(second.messages.map((m) => m.message)), ["n"]);
});

test("an empty first result counts as the baseline, a blocked site does not", () => {
  const first = plan([], { sources: [{ key: "leeg", state: "empty" }, { key: "dicht", state: "blocked" }] });
  assert.deepEqual(Object.keys(first.checkpoint.sources), ["marktplaats", "leeg"]);
  const later = [ad("l", { source: "leeg", first_seen: SINCE + 150 }), ad("d", { source: "dicht", first_seen: SINCE + 150 })];
  assert.deepEqual(urls(plan(later, { previous: accept(first), generated: SINCE + 200 }).messages.map((m) => m.message)), ["l"]);
});

test("old adverts that the first full scan of a new site finds later are not new", () => {
  const DAY = 86400;
  assert.deepEqual(build([ad("deep", { listed_at: SINCE - 30 * DAY })]), []);
  assert.deepEqual(urls(build([ad("fresh", { listed_at: SINCE - 3600 })])), ["fresh"]);
  const settled = { ...PREVIOUS, sources: { marktplaats: SINCE - 20 * DAY } };
  const messages = plan([ad("cheaper", { listed_at: SINCE - 30 * DAY })], { previous: settled }).messages;
  assert.ok(urls(messages.map((m) => m.message)).includes("cheaper"), "a site that has been read for weeks");
});

test("a fact that is read later alerts once, within the first week", () => {
  const HOUR = 3600;
  const first = plan([ad("a", { length_cm: 636 }), ad("b", { mileage: 90000 })]);
  assert.equal(first.messages.length, 0);
  const next = { previous: accept(first), generated: SINCE + HOUR };
  const second = plan([ad("a"), ad("b", { mileage: 90000 })], next);
  assert.deepEqual(urls(second.messages.map((m) => m.message)), ["a"]);
  const twin = ad("twin", { group: "a", first_seen: SINCE + HOUR + 5 });
  assert.equal(plan([ad("a"), twin], { previous: accept(second), generated: SINCE + 2 * HOUR }).messages.length, 0);
  assert.equal(plan([ad("b")], { previous: accept(second), generated: SINCE + 8 * 86400 }).messages.length, 0, "older than a week");
  assert.equal(plan([ad("s", { first_seen: SINCE - 600 })], next).messages.length, 0, "part of the baseline");
});

test("the alerted list holds hashes only and is emptied after a week", () => {
  const first = accept(plan([ad("marktplaats:m123")]));
  assert.deepEqual(Object.values(first.alerted), [SINCE + 10]);
  assert.match(Object.keys(first.alerted)[0], /^[0-9a-f]{16}$/);
  const week = plan([ad("marktplaats:m123")], { previous: first, generated: SINCE + 7 * 86400 + 10 });
  assert.deepEqual(week.checkpoint.alerted, {});
  assert.deepEqual(week.messages, []);
});

test("changed filters do not announce adverts that were already known", () => {
  const long = ad("a", { length_cm: 599 });
  const first = accept(plan([long]));
  const wider = { cfg: config({ length_to: 600 }), generated: SINCE + 200 };
  const second = plan([long, ad("b", { length_cm: 599, first_seen: SINCE + 150 })], { ...wider, previous: first });
  assert.deepEqual(urls(second.messages.map((m) => m.message)), ["b"]);
  assert.deepEqual(plan([long], { ...wider, generated: SINCE + 300, previous: accept(second) }).messages, []);
});

test("alerts can be switched off", () => {
  assert.deepEqual(build([ad("a")], { ...config(), alerts: false }), []);
});

test("up to three separate alerts, above that one summary", () => {
  const many = (n) => Array.from({ length: n }, (_, i) => ad(`n${i}`, { first_seen: SINCE + 1 + i, name: `Bus ${i}` }));
  assert.deepEqual(build(many(3)).map((m) => m.title), ["Bus 2", "Bus 1", "Bus 0"]);
  const [summary, ...rest] = build(many(5));
  assert.equal(rest.length, 0);
  assert.equal(summary.title, "5 nieuwe buscampers");
  assert.equal(summary.body, "Bus 4 · Bus 3 · en 3 andere");
  assert.equal(summary.url, "./");
});

test("an unsafe link opens the dashboard instead", () => {
  for (const url of ["http://example.com/a", "javascript:alert(1)", "https://user:pw@example.com/", null]) {
    assert.equal(build([ad("a", { url })])[0].url, "./");
  }
});

test("rejects unusable input", () => {
  assert.throws(() => planAlerts({ generated: 1 }, config(), null), TypeError);
  assert.throws(() => planAlerts({ listings: [] }, config(), null), TypeError);
});
