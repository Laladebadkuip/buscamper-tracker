"use strict";
/* Runs the GitHub and saving part of static/app.js, which needs no page, against a pretend GitHub. */
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const Filters = require("../static/filters.js");

const source = fs.readFileSync(path.join(__dirname, "../static/app.js"), "utf8");
const end = source.search(/\/\* -+ groups of one vehicle \*\//);
assert.ok(end > 0, "app.js has no section 'groups of one vehicle'");

const TOKEN = "github_pat_old";
function page(answer, token = TOKEN) {
  const saved = new Map(token ? [["buscamper_token", token]] : []), calls = [], notices = [];
  const storage = { getItem: (k) => saved.get(k) ?? null, setItem: (k, v) => saved.set(k, v), removeItem: (k) => saved.delete(k) };
  const context = vm.createContext({
    Filters, structuredClone, TextEncoder, TextDecoder, btoa, atob, setTimeout, URL, Response,
    localStorage: storage, sessionStorage: storage, location: { hostname: "me.github.io", pathname: "/tracker/" },
    notice: () => notices.push(1), buildGroups() {}, render() {},
    fetch: async (url, options = {}) => {
      const call = { url, method: options.method || "GET", auth: options.headers?.Authorization || null, body: options.body };
      calls.push(call);
      return answer(call);
    },
  });
  const app = vm.runInContext(`${source.slice(0, end)}\n;({ GH, S, ghRead, ghFetch, saveConfig, readOnly, tokenHelp, countryName, STATE })`, context);
  return { ...app, calls, notices, saved };
}
const json = (body, status = 200) => new Response(JSON.stringify(body), { status });
const isApi = (call) => call.url.startsWith("https://api.github.com/");
const expiredGitHub = (call) => (isApi(call) ? json({}, 401) : json({ ok: 1 }));

test("a refused token falls back to the public address, without the token", async () => {
  const app = page(expiredGitHub);
  assert.deepEqual({ ...await app.ghRead("state.json") }, { ok: 1 });
  assert.deepEqual(app.calls.map((c) => [isApi(c), c.auth]), [[true, `Bearer ${TOKEN}`], [false, null]]);
  assert.equal(app.GH.expired, true);
  assert.equal(app.notices.length, 1);
  assert.match(app.tokenHelp(), /verlopen/);
  assert.equal(app.saved.get("buscamper_token"), TOKEN, "the token is not removed");

  await app.ghRead("config.json");
  assert.equal(app.calls.filter(isApi).length, 1, "the refused token is not tried again");
});

test("saving with a refused token is rejected before any request", async () => {
  const app = page(expiredGitHub);
  await app.ghRead("state.json");
  const before = app.calls.length;
  await assert.rejects(app.saveConfig((c) => { c.alerts = false; }), /nieuw token/);
  assert.equal(app.calls.length, before);
  assert.equal(app.S.config.alerts, true);
});

test("a token that expires while saving takes the change back", async () => {
  const app = page(expiredGitHub);
  await assert.rejects(app.saveConfig((c) => { c.alerts = false; }), /token/);
  assert.equal(app.S.config.alerts, true);
  assert.equal(app.readOnly(), true);
});

test("a new token works at once, and testing another token does not condemn the stored one", async () => {
  const app = page(expiredGitHub);
  await app.ghRead("state.json");
  app.saved.set("buscamper_token", "github_pat_new");
  assert.equal(app.readOnly(), false);
  await app.ghFetch("", { token: "github_pat_typo" });
  assert.equal(app.readOnly(), false);
});

test("other refusals do not count as an expired token", async () => {
  const app = page(() => json({}, 403));
  await assert.rejects(app.ghRead("state.json"), /weigert/);
  assert.equal(app.GH.expired, false);
});

test("the alert switch is saved and keeps a change from another device", async () => {
  let remote = { alerts: true, favorites: ["a:1"] }, conflicts = 1;
  const app = page((call) => {
    if (call.method === "GET") return json({ sha: "s", content: Buffer.from(JSON.stringify(remote)).toString("base64") });
    if (conflicts-- > 0) { remote = { ...remote, favorites: ["a:1", "b:2"] }; return json({}, 409); }
    remote = JSON.parse(Buffer.from(JSON.parse(call.body).content, "base64"));
    return json({});
  });
  await app.saveConfig((c) => { c.alerts = false; });
  assert.equal(remote.alerts, false);
  assert.deepEqual(remote.favorites, ["a:1", "b:2"]);
  assert.equal(app.S.config.alerts, false);
});

test("country and waiting site names", () => {
  const app = page(expiredGitHub);
  assert.deepEqual(["NL", "XX", "IT"].map(app.countryName), ["Nederland", "Overig land", "IT"]);
  assert.equal(app.STATE.waiting, "Wacht op eerste volledige controle");
});
