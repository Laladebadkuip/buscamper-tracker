"use strict";

/* Shared by the dashboard (window.Filters) and the phone alerts (Node). See docs/contract.md, section 4. */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.Filters = api;
})(typeof self !== "undefined" ? self : this, () => {
  const DEFAULTS = Object.freeze({
    year_from: 2022, year_to: null, length_from: 530, length_to: 550, km_to: 75000, price_from: null, price_to: 100000,
    brands: Object.freeze(["Fiat"]), countries: Object.freeze([]), sources: Object.freeze([]),
    roof: Object.freeze([]), gear: Object.freeze([]), toilet: false, shower: false, heating: false, solar: false,
    beds_from: null, seats_from: null, hide_unknown: false,
  });

  /** Dutch names for the keys that `unknowns` returns. */
  const LABELS = Object.freeze({
    year: "bouwjaar", length: "lengte", km: "kilometerstand", price: "prijs", brands: "basisbus", countries: "land",
    sources: "site", roof: "dak", gear: "versnellingsbak", toilet: "toilet", shower: "douche", heating: "verwarming",
    solar: "zonnepaneel", beds: "slaapplaatsen", seats: "zitplaatsen",
  });

  const RANGES = [
    ["year", "year", "year_from", "year_to"],
    ["length", "length_cm", "length_from", "length_to"],
    ["km", "mileage", null, "km_to"],
    ["price", "price", "price_from", "price_to"],
    ["beds", "beds", "beds_from", null],
    ["seats", "seats", "seats_from", null],
  ];
  const CHOICES = [["countries", "country"], ["sources", "source"], ["roof", "roof"], ["gear", "gear"]];
  const SWITCHES = ["toilet", "shower", "heating", "solar"];
  const EDITABLE = ["name", "base", "converter", "year", "mileage", "length_cm", "roof", "gear", "fuel", "beds", "seats",
    ...SWITCHES];

  const number = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
  /** Compares names without case, accents or outer spaces: "Possl" is "Pössl". */
  const fold = (v) => String(v ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().toLowerCase();
  const list = (v) => (Array.isArray(v) ? v : []);

  /** The van an advert states, or the vans this model is built on. One name: known or almost certain. */
  const vans = (l) => (l.base ? [l.base] : list(l.base_maybe));
  const UNKNOWN_VAN = "Onbekend", NO_CONVERTER = "-";
  const vanChoice = (base, converter) => (converter == null ? base : `${base} > ${converter}`);
  const splitChoice = (choice) => { const [base, converter] = String(choice).split(">").map((x) => x.trim()); return { base, converter }; };

  /** The choices of the brand filter that an advert belongs to, such as ["Fiat", "Fiat > Hymer"]. */
  function vanChoices(l) {
    const on = vans(l), base = on.length === 1 ? on[0] : UNKNOWN_VAN;
    return [base, vanChoice(base, l.converter || NO_CONVERTER)];
  }

  /** True, false or null (unknown) for one choice. A loose converter such as "Hymer" still works. */
  function onVan(l, choice) {
    const { base, converter } = splitChoice(choice), want = fold(base), mine = fold(l.converter);
    if (converter && (converter === NO_CONVERTER ? mine : mine !== fold(converter))) return false;
    const on = vans(l).map(fold), brands = list(l.brands).map(fold).filter(Boolean);
    if (want === fold(UNKNOWN_VAN)) return on.length !== 1;
    if ((on.length === 1 && on[0] === want) || (!converter && brands.includes(want))) return true;
    return (on.length > 1 && on.includes(want)) || (!on.length && (mine || !brands.length)) ? null : false;
  }

  /** The first version started with Fiat and Hymer as two loose brands. */
  const upgrade = (filters) => (filters && list(filters.brands).length === 2 && ["Fiat", "Hymer"].every((b) => filters.brands.includes(b))
    ? { ...filters, brands: ["Fiat"] } : filters);

  /** For every active filter: [name, true | false | null], where null means that the advert does not say. */
  function check(listing, filters) {
    const l = listing || {}, f = filters || {}, out = [];
    for (const [name, field, fromKey, toKey] of RANGES) {
      const from = fromKey && number(f[fromKey]), to = toKey && number(f[toKey]);
      if (from == null && to == null) continue;
      const value = number(l[field]);
      out.push([name, value == null ? null : (from == null || value >= from) && (to == null || value <= to)]);
    }
    if (list(f.brands).length) {
      const answers = f.brands.map((choice) => onVan(l, choice));
      out.push(["brands", answers.includes(true) ? true : answers.includes(null) ? null : false]);
    }
    for (const [name, field] of CHOICES) {
      if (list(f[name]).length) out.push([name, l[field] ? f[name].includes(l[field]) : null]);
    }
    for (const name of SWITCHES) {
      if (f[name]) out.push([name, l[name] == null ? null : Boolean(l[name])]);
    }
    return out;
  }

  /** A missing value passes, unless hide_unknown is on. */
  const matches = (listing, filters) =>
    check(listing, filters).every(([, ok]) => (ok == null ? !filters.hide_unknown : ok));

  /** Names of the active filters that the advert says nothing about, such as ["length", "toilet"]. */
  const unknowns = (listing, filters) => check(listing, filters).filter(([, ok]) => ok == null).map(([name]) => name);

  /** Returns the listing with your corrections. `edits` is config.edits: {"<id>": {field: value}}. */
  function apply(listing, edits) {
    const mine = edits && Object.hasOwn(edits, listing.id) ? edits[listing.id] : null;
    if (!mine || typeof mine !== "object") return listing;
    const out = { ...listing };
    for (const key of EDITABLE) if (Object.hasOwn(mine, key)) out[key] = mine[key];
    if (Object.hasOwn(mine, "length_cm")) out.length_est = 0;
    if (Object.hasOwn(mine, "base") || Object.hasOwn(mine, "converter")) {
      out.base_maybe = [];
      const replaced = [listing.base, listing.converter].map(fold);
      const kept = list(listing.brands).filter((b) => !replaced.includes(fold(b)));
      const seen = new Set();
      out.brands = [out.base, out.converter, ...kept].filter((b) => fold(b) && !seen.has(fold(b)) && seen.add(fold(b)));
    }
    return out;
  }

  return { DEFAULTS, LABELS, EDITABLE, UNKNOWN_VAN, NO_CONVERTER, matches, unknowns, apply, fold, vans, vanChoices, splitChoice, upgrade };
});
