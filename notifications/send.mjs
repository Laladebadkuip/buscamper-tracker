import { setTimeout as sleep } from "node:timers/promises";
import { sendNotification } from "web-push";
import { planAlerts } from "./listings.cjs";

// The subscription and signing key come only from the WEB_PUSH secret. The public data
// branch supplies listings, filters and a non-secret checkpoint, never a push endpoint.
export function readPairing(value) {
  const pair = JSON.parse(Buffer.from(value.trim(), "base64url").toString("utf8"));
  const url = new URL(pair.subscription.endpoint);
  const supported = /^(?:([a-z0-9-]+\.)*push\.apple\.com|fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|([a-z0-9-]+\.)*notify\.windows\.com)$/;
  const key = (v, size) => typeof v === "string" && /^[A-Za-z0-9_-]+$/.test(v) && Buffer.from(v, "base64url").length === size;
  if (url.protocol !== "https:" || url.port || url.username || url.password || !supported.test(url.hostname) ||
      !key(pair.id, 16) || !key(pair.publicKey, 65) || !key(pair.privateKey, 32) ||
      !key(pair.subscription.keys?.p256dh, 65) || !key(pair.subscription.keys?.auth, 16)) throw new Error("Invalid WEB_PUSH pairing");
  return pair;
}

const welcome = (config) => ({
  title: "Je telefoon is gekoppeld",
  body: config?.alerts === false
    ? "Meldingen staan nu uit in de instellingen van Buscamper Tracker."
    : "Buscamper Tracker stuurt een melding bij nieuwe buscampers die bij je filters passen.",
  tag: "buscamper-welkom", url: "./",
});

export async function notify({ pair, state, config, previous, save, send = sendNotification, subject }) {
  const { id, publicKey, privateKey, subscription } = pair;
  const linked = previous?.id === id;
  if (linked && previous.expired) return;
  if (!Number.isFinite(state?.generated) || state.generated <= 0) throw new Error("Invalid scan time");
  if (linked && state.generated <= previous.through) return;
  const { messages, checkpoint } = planAlerts(state, config, linked ? previous : null);
  if (!linked) messages.unshift({ message: welcome(config), marks: [] });

  let accepted = 0;
  for (const { message, marks } of messages) {
    try {
      await send(subscription, JSON.stringify(message), {
        vapidDetails: { subject, publicKey, privateKey },
        TTL: 86400, timeout: 15000, topic: message.tag.slice(-32),
      });
      accepted++;
      for (const [advert, ts] of marks) checkpoint.alerted[advert] = ts;
    } catch (error) {
      if ([404, 410].includes(error.statusCode)) {
        await save({ id, expired: true });
        console.warn("Push subscription expired. Pair the phone again.");
        return;
      }
      // Remember what was accepted. The old `through` lets the next run handle the rest, also without a new scan.
      if (linked) await save({ id, ...checkpoint, through: previous.through });
      throw error;
    }
  }
  await save({ id, ...checkpoint });
  console.log(`Push service accepted ${accepted} notification(s).`);
}

export async function run(env, { request = fetch, send = sendNotification, wait = sleep } = {}) {
  if (!env.WEB_PUSH) return;
  const pair = readPairing(env.WEB_PUSH);
  const repo = env.GITHUB_REPOSITORY;
  const contents = `https://api.github.com/repos/${repo}/contents/`;
  const headers = { Authorization: "Bearer " + env.GH_TOKEN, Accept: "application/vnd.github+json" };
  const statusUrl = contents + "push-status.json";

  async function readRaw(name) {
    const response = await request(`${contents}${name}?ref=data`, {
      headers: { ...headers, Accept: "application/vnd.github.raw+json" },
    });
    if (response.status === 404) return null;
    if (!response.ok) throw new Error(`Could not read ${name}`);
    return response.json();
  }
  async function readCheckpoint() {
    const response = await request(statusUrl + "?ref=data", { headers });
    if (response.status === 404) return null;
    if (!response.ok) throw new Error("Could not read delivery checkpoint");
    return response.json();
  }

  let file = await readCheckpoint();
  let previous = null;
  // A damaged checkpoint counts as no checkpoint.
  try { previous = file && JSON.parse(Buffer.from(file.content, "base64").toString("utf8")); } catch { /* start again */ }
  if (previous?.id === pair.id && previous.expired) return;
  const state = await readRaw("state.json");
  if (!state) {
    console.log("No scan results yet.");
    return;
  }
  const config = await readRaw("config.json") ?? state.config ?? {};

  await notify({
    pair, previous, state, config, send, subject: "https://github.com/" + repo,
    // One small commit that contains only push-status.json. GitHub answers 409 when
    // another commit reached the branch at the same moment; then read the file again and retry.
    async save(checkpoint) {
      for (let attempt = 1; ; attempt++) {
        const response = await request(statusUrl, {
          method: "PUT", headers: { ...headers, "Content-Type": "application/json" },
          body: JSON.stringify({
            branch: "data", message: "Voortgang meldingen bijwerken", sha: file?.sha,
            content: Buffer.from(JSON.stringify(checkpoint)).toString("base64"),
          }),
        });
        if (response.ok) {
          file = { sha: (await response.json()).content?.sha };
          return;
        }
        if (attempt === 5 || !(response.status === 409 || response.status === 422 || response.status >= 500)) {
          throw new Error("Could not record alert progress");
        }
        await wait(attempt * 2000);
        file = await readCheckpoint();
      }
    },
  });
}

// Never log exception bodies, URLs or subscription data: Actions logs are public.
if (import.meta.main) {
  run(process.env).catch((error) => {
    const code = Number.isInteger(error?.statusCode) ? ` (HTTP ${error.statusCode})` : "";
    console.error(`Alerts failed${code}. Check the WEB_PUSH secret and the data branch. The next run tries again.`);
    process.exitCode = 1;
  });
}
