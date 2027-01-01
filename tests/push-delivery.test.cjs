"use strict";

const assert = require("node:assert/strict");
const { test } = require("node:test");
const { readFileSync } = require("node:fs");
const { webcrypto, randomBytes, createECDH } = require("node:crypto");
const vm = require("node:vm");
const { run, readPairing, notify } = require("../notifications/send.mjs");
const { generateRequestDetails } = require("../notifications/node_modules/web-push");

// Just enough DOM for the settings panel.
function element(name) {
  const self = {
    name, children: [], text: "", listeners: {}, attributes: {},
    get textContent() { return self.text + self.children.map((c) => typeof c === "string" ? c : c.textContent).join(""); },
    set textContent(value) { self.text = value; self.children = []; },
    append(...nodes) { self.children.push(...nodes); },
    replaceChildren(...nodes) { self.text = ""; self.children = nodes; },
    setAttribute(key, value) { self.attributes[key] = value; },
    addEventListener(type, callback) { self.listeners[type] = callback; },
    contains: () => false,
    all(tag) { return self.children.flatMap((c) => typeof c === "string" ? [] : [...(c.name === tag ? [c] : []), ...c.all(tag)]); },
  };
  return self;
}

function device(href = "https://example.github.io/buscamper-tracker/") {
  let subscription, copied, status;
  const seen = new Map();
  const url = new URL(href);
  const scope = new URL("./", href).href;
  const section = element("section");
  const registration = { scope, pushManager: {
    getSubscription: async () => subscription,
    async subscribe({ userVisibleOnly, applicationServerKey }) {
      assert.equal(userVisibleOnly, true);
      assert.equal(applicationServerKey.length, 65);
      const endpoint = "https://web.push.apple.com/test";
      const keys = { p256dh: createECDH("prime256v1").generateKeys().toString("base64url"), auth: randomBytes(16).toString("base64url") };
      subscription = { endpoint, toJSON: () => ({ endpoint, keys }), unsubscribe: async () => { subscription = null; return true; } };
      return subscription;
    },
  }};
  const context = {
    URL, btoa, TextEncoder, crypto: webcrypto,
    location: { href, hostname: url.hostname, pathname: url.pathname },
    document: { readyState: "complete", activeElement: null, createElement: element, getElementById: (id) => id === "push-settings" ? section : null },
    fetch: async (address) => {
      assert.match(address, /^https:\/\/raw\.githubusercontent\.com\/example\/buscamper-tracker\/data\/push-status\.json\?t=\d+$/);
      return status ? Response.json(status) : new Response(null, { status: 404 });
    },
    localStorage: { getItem: (k) => seen.get(k), setItem: (k, v) => seen.set(k, v), removeItem: (k) => seen.delete(k) },
    navigator: {
      userAgent: "iPhone", standalone: true, clipboard: { writeText: async (v) => { copied = v; } },
      serviceWorker: {
        getRegistration: async () => registration, ready: Promise.resolve(registration),
        register: async (name) => { assert.equal(name, "./push-sw.js"); return registration; },
      },
    },
    Notification: { permission: "default", async requestPermission() { return this.permission = "granted"; } },
    matchMedia: () => ({ matches: false }), PushManager: class {}, isSecureContext: true,
  };
  context.window = context;
  vm.runInNewContext(readFileSync(require.resolve("../static/push-client.js"), "utf8"), context);
  return { push: context.BuscamperPush, context, seen, section, copy: () => copied, confirm: (v) => { status = v; } };
}

async function setup() {
  const d = device();
  const permission = d.push.enable();
  assert.equal(d.context.Notification.permission, "granted", "permission is requested within the tap");
  assert.equal(await permission, "pending");
  await d.push.copy();
  return { ...d, pair: readPairing(d.copy()) };
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 20));
const START = 1_800_000_000;
const linked = (pair, fields = {}) => ({ id: pair.id, through: START, sources: { x: START }, alerted: {}, ...fields });
const sample = (generated, times) => ({
  generated, listings: times.map((first_seen) => ({
    id: "ad-" + first_seen, group: "ad-" + first_seen, first_seen, active: 1, name: "Hymer Free 540",
    year: 2023, length_cm: 541, price: 60000, mileage: 1000, brands: ["Fiat", "Hymer"], country: "NL", source: "x",
    url: "https://example.com/" + first_seen,
  })),
});

// A data branch in memory.
function branch(files, { conflicts = 0 } = {}) {
  const log = { puts: [], files, conflicts };
  log.request = async (url, opts) => {
    assert.ok(url.startsWith("https://api.github.com/repos/example/buscamper-tracker/contents/"));
    const name = url.split("/contents/")[1].replace("?ref=data", "");
    if (opts.method === "PUT") {
      assert.equal(name, "push-status.json");
      const body = JSON.parse(opts.body);
      assert.equal(body.branch, "data");
      log.puts.push(body);
      if (log.conflicts-- > 0) return new Response(null, { status: 409 });
      files[name] = JSON.parse(Buffer.from(body.content, "base64"));
      return Response.json({ content: { sha: "sha-" + log.puts.length } });
    }
    if (!(name in files)) return new Response(null, { status: 404 });
    return name === "push-status.json"
      ? Response.json({ sha: "sha-now", content: Buffer.from(JSON.stringify(files[name])).toString("base64") })
      : Response.json(files[name]);
  };
  return log;
}
const environment = (d) => ({ WEB_PUSH: d.copy(), GH_TOKEN: "mock", GITHUB_REPOSITORY: "example/buscamper-tracker" });

test("local, iPhone browser, blocked and unsupported modes never ask for permission", async () => {
  assert.equal(await device("http://localhost:8643/").push.status(), "local");
  const { context: c, push } = device();
  c.navigator.standalone = false;
  assert.equal(await push.status(), "install");
  c.navigator.standalone = true;
  assert.equal(await push.status(), "off");
  c.Notification.permission = "denied";
  assert.equal(await push.status(), "denied");
  c.Notification = undefined;
  assert.equal(await push.status(), "unsupported");
});

test("the panel shows a note locally and walks through the setup online", async () => {
  const local = device("http://localhost:8643/");
  await settle();
  assert.match(local.section.textContent, /alleen in de online versie/);
  assert.equal(local.section.all("button").length, 0);

  const d = device();
  await settle();
  const click = async (label) => {
    const button = d.section.all("button").find((b) => b.textContent === label);
    assert.ok(button, label);
    assert.equal(button.type, "button");
    button.listeners.click();
    await settle();
  };
  await click("Meldingen aanzetten");
  await click("Kopieer koppelcode");
  const pair = readPairing(d.copy());
  assert.match(d.section.textContent, /Koppelcode gekopieerd/);
  for (const secret of [d.copy(), pair.privateKey, pair.subscription.endpoint, pair.subscription.keys.auth]) {
    assert.ok(!d.section.textContent.includes(secret));
    assert.ok(![...d.seen.values()].includes(secret));
  }
  assert.equal(d.section.all("a")[0].href, "https://github.com/example/buscamper-tracker/settings/secrets/actions");
  d.confirm({ id: pair.id, through: 1 });
  await click("Controleer opnieuw");
  assert.match(d.section.textContent, /Meldingen staan aan op dit apparaat/);
  await click("Uitzetten op dit apparaat");
  assert.match(d.section.textContent, /Verwijder ook het geheim WEB_PUSH/);
});

test("the browser bundle produces a signed encrypted request and only a public checkpoint", async () => {
  const d = await setup();
  const { pair, push } = d;
  assert.deepEqual([...d.seen.values()], [pair.id]);
  assert.equal(await push.status(), "pending");
  const data = branch({ "state.json": sample(START, [START - 11]) });
  const sent = [];
  const send = async (sub, body, options) => {
    const details = generateRequestDetails(sub, body, options);
    assert.match(details.headers.Authorization, /^vapid /);
    assert.equal(details.headers["Content-Encoding"], "aes128gcm");
    assert.ok(!details.body.includes("Buscamper Tracker"));
    sent.push(JSON.parse(body).tag);
  };
  await run(environment(d), { request: data.request, send });
  await run(environment(d), { request: data.request, send });
  assert.deepEqual(sent, ["buscamper-welkom"]);
  const { filters, ...checkpoint } = data.files["push-status.json"];
  assert.match(filters, /^[0-9a-f]{16}$/);
  assert.deepEqual(checkpoint, linked(pair));
  d.confirm(data.files["push-status.json"]);
  assert.equal(await push.status(), "on");
  await assert.rejects(push.copy());
  assert.equal(await push.disable(), "off");
  assert.equal(await push.status(), "off");
});

test("after a partly failed batch a new van never brings back alerts that were sent", async () => {
  const { pair } = await setup();
  const link = (n) => "https://example.com/" + (START + n);
  let previous = linked(pair), fail = true;
  const messages = [];
  const attempt = (state) => notify({ pair, state, config: {}, previous, save: async (v) => { previous = v; }, send: async (_, body) => {
    if (fail && messages.length === 2) throw Object.assign(new Error(), { statusCode: 503 });
    messages.push(JSON.parse(body).url);
  }});
  await assert.rejects(attempt(sample(START + 30, [START - 1, START + 1, START + 2, START + 3])));
  assert.equal(previous.through, START);
  assert.equal(Object.keys(previous.alerted).length, 2);
  fail = false;
  const state = sample(START + 60, [START - 1, START + 1, START + 2, START + 3, START + 40]);
  await attempt(state);
  await attempt(state);
  assert.deepEqual(messages, [link(3), link(2), link(40), link(1)]);
  assert.equal(previous.through, START + 60);
  assert.equal(Object.keys(previous.alerted).length, 4);
});

test("the failed rest is retried without a new scan", async () => {
  const { pair } = await setup();
  let previous = linked(pair), calls = 0;
  const attempt = () => notify({ pair, state: sample(START + 30, [START + 1]), config: {}, previous,
    save: async (v) => { previous = v; }, send: async () => { if (++calls === 1) throw new Error("timeout"); } });
  await assert.rejects(attempt());
  await attempt();
  await attempt();
  assert.equal(calls, 2);
});

test("a failed welcome is sent again", async () => {
  const { pair } = await setup();
  let previous = null, calls = 0;
  const attempt = () => notify({ pair, state: sample(START + 30, [START + 1]), config: {}, previous,
    save: async (v) => { previous = v; }, send: async () => { if (++calls === 1) throw new Error("timeout"); } });
  await assert.rejects(attempt());
  assert.equal(previous, null);
  await attempt();
  assert.equal(calls, 2);
  assert.equal(previous.id, pair.id);
});

test("config.json decides, and switching alerts off does not queue adverts for later", async () => {
  const d = await setup();
  const { pair } = d;
  const data = branch({
    "state.json": { ...sample(START + 30, [START + 1]), config: { alerts: true } },
    "config.json": { alerts: false },
    "push-status.json": linked(pair),
  });
  const sent = [];
  const send = async (_, body) => { sent.push(JSON.parse(body).url); };
  await run(environment(d), { request: data.request, send });
  data.files["config.json"] = { alerts: true };
  data.files["state.json"].generated += 30;
  await run(environment(d), { request: data.request, send });
  assert.deepEqual(sent, []);
  data.files["state.json"] = sample(START + 90, [START + 80]);
  await run(environment(d), { request: data.request, send });
  assert.equal(sent.length, 1);
});

test("a simultaneous commit on the data branch is retried without sending twice", async () => {
  const d = await setup();
  const data = branch({ "state.json": sample(START + 30, []) }, { conflicts: 2 });
  let sent = 0;
  await run(environment(d), { request: data.request, send: async () => { sent++; }, wait: async () => {} });
  assert.equal(sent, 1);
  assert.equal(data.puts.length, 3);
  assert.equal(data.files["push-status.json"].id, d.pair.id);
});

test("expired phones stop retries, and a replacement gets its own welcome", async () => {
  const { pair } = await setup();
  let previous, attempts = 0;
  const attempt = () => notify({ pair, previous, state: sample(START + 1, []), config: {},
    save: async (v) => { previous = v; }, send: async () => {
      if (++attempts === 1) throw Object.assign(new Error(), { statusCode: 410 });
    }});
  await attempt();
  await attempt();
  assert.equal(attempts, 1);
  assert.deepEqual(previous, { id: pair.id, expired: true });
  pair.id = randomBytes(16).toString("base64url");
  await attempt();
  assert.equal(attempts, 2);
});

test("no secret or no scan yet means nothing is sent, and a non-push destination is rejected", async () => {
  await run({}, { request: () => assert.fail() });
  const d = await setup();
  await run(environment(d), { request: branch({}).request, send: () => assert.fail() });
  d.pair.subscription.endpoint = "https://push.apple.com.example.org/test";
  assert.throws(() => readPairing(Buffer.from(JSON.stringify(d.pair)).toString("base64url")));
});
