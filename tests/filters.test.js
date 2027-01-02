"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const Filters = require("../static/filters.js");

const van = (over = {}) => ({
  id: "x:1", source: "x", country: "NL", brands: ["Fiat", "Hymer"], base: "Fiat", converter: "Hymer", year: 2023,
  length_cm: 541, length_est: 0, mileage: 40000, price: 70000, roof: "hoogdak", gear: "automaat", beds: 2, seats: 4,
  toilet: 1, shower: 1, heating: 1, solar: 0, ...over,
});
const only = (filters) => ({ hide_unknown: false, ...filters });

test("the starting filters accept a fitting van and equal the contract", () => {
  assert.equal(Filters.matches(van(), Filters.DEFAULTS), true);
  assert.deepEqual(Object.keys(Filters.DEFAULTS).length, 19);
  assert.deepEqual([...Filters.DEFAULTS.brands], ["Fiat"]);
});

test("empty, null, false and absent filters restrict nothing", () => {
  const nothing = { id: "x:2" };
  for (const f of [{}, null, undefined, { brands: [], roof: [], year_from: null, toilet: false, hide_unknown: true }]) {
    assert.equal(Filters.matches(nothing, f), true);
    assert.deepEqual(Filters.unknowns(nothing, f), []);
  }
});

test("range limits are inclusive on both sides", () => {
  const f = only({ length_from: 530, length_to: 550 });
  for (const [cm, ok] of [[529, false], [530, true], [550, true], [551, false]]) {
    assert.equal(Filters.matches(van({ length_cm: cm }), f), ok, `${cm} cm`);
  }
  assert.equal(Filters.matches(van({ mileage: 75000 }), only({ km_to: 75000 })), true);
  assert.equal(Filters.matches(van({ mileage: 75001 }), only({ km_to: 75000 })), false);
  assert.equal(Filters.matches(van({ mileage: 0 }), only({ km_to: 0 })), true);
  assert.equal(Filters.matches(van({ price: 69999 }), only({ price_from: 70000 })), false);
});

test("unknown values pass and are named, hide_unknown drops them", () => {
  const bare = van({ base: "", converter: "", length_cm: null, toilet: null, roof: "", beds: undefined, gear: "", brands: [], price: null });
  const f = only({ length_from: 530, toilet: true, roof: ["hefdak"], beds_from: 2, gear: ["automaat"], brands: ["Fiat"],
    price_to: 100000, year_from: 2022 });
  assert.equal(Filters.matches(bare, f), true);
  assert.deepEqual(Filters.unknowns(bare, f).sort(), ["beds", "brands", "gear", "length", "price", "roof", "toilet"]);
  for (const name of Filters.unknowns(bare, f)) assert.ok(Filters.LABELS[name]);
  assert.equal(Filters.matches(bare, { ...f, hide_unknown: true }), false);
});

test("an unknown value does not excuse another value that fails", () => {
  assert.equal(Filters.matches(van({ length_cm: null, year: 2019 }), Filters.DEFAULTS), false);
});

test("hide_unknown ignores unknown facts without an active filter", () => {
  assert.equal(Filters.matches(van({ beds: null, solar: null }), { ...Filters.DEFAULTS, hide_unknown: true }), true);
});

test("explicitly absent equipment fails, unlike unknown equipment", () => {
  assert.equal(Filters.matches(van({ solar: 0 }), only({ solar: true })), false);
  assert.deepEqual(Filters.unknowns(van({ solar: 0 }), only({ solar: true })), []);
  assert.equal(Filters.matches(van({ solar: null }), only({ solar: true })), true);
});

test("a brand matches through the van make or the converter", () => {
  for (const brands of [["Fiat"], ["Hymer"], ["hymer "]]) assert.equal(Filters.matches(van(), only({ brands })), true);
  assert.equal(Filters.matches(van(), only({ brands: ["Volkswagen"] })), false);
  const possl = van({ base: "Citroën", converter: "Pössl", brands: ["Citroën", "Pössl"] });
  assert.equal(Filters.matches(possl, only({ brands: ["Possl"] })), true);
  assert.equal(Filters.matches(possl, Filters.DEFAULTS), false);
});

test("brands are ordered by the van they are built on", () => {
  const fits = (l, ...brands) => (Filters.unknowns(l, only({ brands })).length ? "unknown" : Filters.matches(l, only({ brands })));
  const hymer = van(), plain = van({ base: "Volkswagen", converter: "", brands: ["Volkswagen"] });
  assert.deepEqual([fits(hymer, "Fiat"), fits(hymer, "Fiat > Hymer"), fits(hymer, "Fiat > Pössl"), fits(hymer, "Mercedes > Hymer")], [true, true, false, false]);
  assert.deepEqual([fits(plain, "Volkswagen > -"), fits(hymer, "Fiat > -"), fits(plain, "Fiat", "Volkswagen")], [true, false, true]);
  const probably = van({ base: "", base_maybe: ["Fiat"], brands: ["Hymer"] });
  assert.deepEqual([fits(probably, "Fiat"), fits(probably, "Mercedes"), fits(probably, "Onbekend")], [true, false, false]);
  const either = van({ base: "", base_maybe: ["Citroën", "Fiat"], converter: "Pössl", brands: ["Pössl"] });
  assert.deepEqual([fits(either, "Fiat"), fits(either, "Fiat > Pössl"), fits(either, "Ford"), fits(either, "Onbekend"), fits(either, "Ford", "Fiat")],
    ["unknown", "unknown", false, true, "unknown"]);
  assert.deepEqual(Filters.vanChoices(probably), ["Fiat", "Fiat > Hymer"]);
  assert.deepEqual(Filters.vanChoices(either), ["Onbekend", "Onbekend > Pössl"]);
  assert.deepEqual(Filters.upgrade({ brands: ["Hymer", "Fiat"], km_to: 5 }), { brands: ["Fiat"], km_to: 5 });
  assert.deepEqual(Filters.upgrade({ brands: ["Hymer"] }), { brands: ["Hymer"] });
});

test("an estimated length filters like a stated one and is not unknown", () => {
  const f = { ...Filters.DEFAULTS, hide_unknown: true };
  assert.equal(Filters.matches(van({ length_est: 1 }), f), true);
  assert.equal(Filters.matches(van({ length_cm: 599, length_est: 1 }), f), false);
  assert.deepEqual(Filters.unknowns(van({ length_est: 1 }), f), []);
});

test("choices accept any ticked value", () => {
  assert.equal(Filters.matches(van({ roof: "hoogdak_hefdak" }), only({ roof: ["hefdak", "hoogdak_hefdak"] })), true);
  assert.equal(Filters.matches(van(), only({ roof: ["hefdak"] })), false);
  assert.equal(Filters.matches(van(), only({ countries: ["DE", "BE"] })), false);
  assert.equal(Filters.matches(van(), only({ sources: ["x"] })), true);
});

test("apply returns a corrected copy and leaves the listing alone", () => {
  const before = van({ length_cm: 599, length_est: 1 });
  const after = Filters.apply(before, { "x:1": { length_cm: 541, toilet: null, url: "https://evil.example" } });
  assert.deepEqual([after.length_cm, after.length_est, after.toilet, after.url], [541, 0, null, undefined]);
  assert.deepEqual([before.length_cm, before.length_est, before.toilet], [599, 1, 1]);
  assert.equal(Filters.matches(after, Filters.DEFAULTS), true);
});

test("apply updates the brands with the make and converter", () => {
  const after = Filters.apply(van(), { "x:1": { converter: "Pössl" } });
  assert.deepEqual(after.brands, ["Fiat", "Pössl"]);
  assert.deepEqual(Filters.apply(van(), { "x:1": { base: "", converter: "Hymer" } }).brands, ["Hymer"]);
});

test("apply without edits for this advert returns it unchanged", () => {
  const l = van();
  for (const edits of [undefined, null, {}, { "x:2": { year: 2020 } }, { "x:1": null }]) assert.equal(Filters.apply(l, edits), l);
});
