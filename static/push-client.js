"use strict";

// Phone alerts: fills <section id="push-settings"> in the settings dialog.
// The subscription and its signing key stay in this tab's memory until the user copies them into
// a GitHub Actions secret. Only a random pairing id is kept in localStorage.
(() => {
  const repo = (() => {
    const owner = /^([a-z0-9-]+)\.github\.io$/i.exec(location.hostname)?.[1];
    if (!owner) return null;
    const name = location.pathname.split("/")[1];
    return { owner, name: name && !name.includes(".") ? decodeURIComponent(name) : `${owner}.github.io` };
  })();
  const path = repo && `${encodeURIComponent(repo.owner)}/${encodeURIComponent(repo.name)}`;
  const secretsUrl = repo ? `https://github.com/${path}/settings/secrets/actions` : "";
  const workflowUrl = repo ? `https://github.com/${path}/actions/workflows/notify.yml` : "";
  const storageKey = `buscamper-push:${path}`;
  const encode = (bytes) => btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  let pending = null;

  function availability() {
    if (!repo) return "local";
    const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) ||
      (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    if (ios && !navigator.standalone && !matchMedia("(display-mode: standalone)").matches) return "install";
    if (!window.isSecureContext || !navigator.serviceWorker || !window.Notification ||
        !window.PushManager || !crypto.subtle || !navigator.clipboard?.writeText) return "unsupported";
    return Notification.permission === "denied" ? "denied" : null;
  }

  async function subscription() {
    const registration = await navigator.serviceWorker.getRegistration("./");
    return registration?.scope === new URL("./", location.href).href
      ? registration.pushManager.getSubscription() : null;
  }

  async function checkpoint() {
    const response = await fetch(`https://raw.githubusercontent.com/${path}/data/push-status.json?t=${Date.now()}`, { cache: "no-store" });
    if (response.status === 404) return null;
    if (!response.ok) throw new Error("Could not read the alert status.");
    return response.json();
  }

  async function status() {
    const unavailable = availability();
    if (unavailable) return unavailable;
    const sub = await subscription();
    if (!sub) {
      pending = null;
      localStorage.removeItem(storageKey);
      return "off";
    }
    const id = localStorage.getItem(storageKey);
    if (!id) return "unlinked";
    const progress = await checkpoint();
    if (progress?.id === id) {
      pending = null;
      return progress.expired ? "unlinked" : "on";
    }
    return pending?.id === id ? "pending" : "unlinked";
  }

  async function enable() {
    if (availability()) throw new Error("Web Push is unavailable on this device.");
    // Safari only shows the permission prompt directly after a tap.
    if (Notification.permission !== "granted" && await Notification.requestPermission() !== "granted") {
      throw new Error("Notification permission was not granted.");
    }
    await navigator.serviceWorker.register("./push-sw.js", { scope: "./" });
    const registration = await navigator.serviceWorker.ready;
    if (registration.scope !== new URL("./", location.href).href || await registration.pushManager.getSubscription()) {
      throw new Error("Check the existing subscription before setting up alerts.");
    }
    const pair = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
    const publicBytes = new Uint8Array(await crypto.subtle.exportKey("raw", pair.publicKey));
    const { d: privateKey } = await crypto.subtle.exportKey("jwk", pair.privateKey);
    const id = encode(crypto.getRandomValues(new Uint8Array(16)));
    const sub = await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: publicBytes });
    try {
      pending = { id, publicKey: encode(publicBytes), privateKey, subscription: sub.toJSON() };
      localStorage.setItem(storageKey, id);
    } catch (error) {
      pending = null;
      await sub.unsubscribe();
      throw error;
    }
    return "pending";
  }

  async function copy() {
    if (!pending || pending.id !== localStorage.getItem(storageKey)) throw new Error("Set up alerts again.");
    // One opaque value, so GitHub can mask it as a whole in its logs.
    await navigator.clipboard.writeText(encode(new TextEncoder().encode(JSON.stringify(pending))));
  }

  async function disable() {
    const sub = await subscription();
    if (sub && !await sub.unsubscribe() && await subscription()) throw new Error("Could not unsubscribe.");
    pending = null;
    localStorage.removeItem(storageKey);
    return "off";
  }

  window.BuscamperPush = { status, enable, copy, disable };

  // ---------- settings panel ----------

  const SCREENS = {
    local: { text: ["Meldingen op je telefoon werken alleen in de online versie op GitHub Pages."] },
    install: {
      text: ["Op een iPhone of iPad werken meldingen alleen als de tracker op je beginscherm staat. Je hebt iOS 16.4 of nieuwer nodig."],
      steps: [
        "Open deze pagina in Safari.",
        "Tik op Deel en kies Zet op beginscherm. Zie je Open als webapp, zet dat dan aan.",
        "Open Buscamper Tracker vanaf je beginscherm en ga terug naar deze instellingen.",
      ],
    },
    unsupported: { text: ["Deze browser ondersteunt geen meldingen. Gebruik op een iPhone iOS 16.4 of nieuwer, of op Android een recente versie van Chrome."] },
    denied: { text: ["Meldingen zijn geblokkeerd. Sta ze toe in de instellingen van je telefoon of browser en controleer daarna opnieuw."], buttons: ["check"] },
    off: { text: ["Krijg een melding als er een nieuwe buscamper is die bij je beginfilters past."], buttons: ["enable"] },
    pending: {
      text: ["Nog één stap: bewaar de koppelcode als geheim in GitHub. Laat deze pagina open tot dat klaar is."],
      steps: [
        "Tik op Kopieer koppelcode.",
        "Open GitHub met de link hieronder en log in.",
        "Kies New repository secret met de naam WEB_PUSH. Bestaat WEB_PUSH al, kies dan het potlood om het te vervangen.",
        "Plak de code bij Secret en bewaar.",
        "Na de volgende controle krijg je een welkomstmelding. Sneller testen: open Meldingen versturen en kies Run workflow.",
      ],
      hint: "De koppelcode is privé. Plak hem nergens anders.",
      buttons: ["copy", "check", "disable"], links: true,
    },
    unlinked: {
      text: ["Dit apparaat is nog niet gekoppeld, of de koppeling is verlopen. Heb je de code net bewaard, controleer dan over een paar minuten opnieuw. Stel de meldingen anders opnieuw in."],
      buttons: ["check", "reset"], links: true,
    },
    on: { text: ["Meldingen staan aan op dit apparaat."], buttons: ["check", "disable"] },
    error: { text: ["De status van de meldingen kon niet worden gelezen."], buttons: ["check"] },
  };
  const LABELS = {
    enable: "Meldingen aanzetten", copy: "Kopieer koppelcode", check: "Controleer opnieuw",
    disable: "Uitzetten op dit apparaat", reset: "Opnieuw instellen",
  };
  const PRIMARY = new Set(["enable", "copy", "reset"]);

  function start() {
    const section = document.getElementById("push-settings");
    if (!section) return;
    let screen = null;
    let busy = false;
    const node = (name, text, className) => {
      const element = document.createElement(name);
      if (text) element.textContent = text;
      if (className) element.className = className;
      return element;
    };
    const link = (text, href) => {
      const element = node("a", text);
      element.href = href;
      element.target = "_blank";
      element.rel = "noopener noreferrer";
      return element;
    };
    const content = node("div");
    const feedback = node("p", "", "message");
    feedback.setAttribute("role", "status");
    section.replaceChildren(node("h3", "Meldingen op je telefoon"), content, feedback);

    function render(next) {
      if (next === screen) return;
      // Replacing the focused button would drop keyboard focus out of the dialog.
      const hadFocus = content.contains(document.activeElement);
      screen = next;
      const { text, steps = [], hint, buttons = [], links } = SCREENS[next];
      const parts = text.map((line) => node("p", line, "hint"));
      if (steps.length) {
        const list = node("ol", "", "hint");
        list.append(...steps.map((step) => node("li", step)));
        parts.push(list);
      }
      if (hint) parts.push(node("p", hint, "hint"));
      if (links) {
        const row = node("p", "", "hint");
        row.append(link("Geheimen op GitHub", secretsUrl), " · ", link("Meldingen versturen", workflowUrl));
        parts.push(row);
      }
      if (buttons.length) {
        const row = node("div", "", "actions");
        for (const action of buttons) {
          const button = node("button", LABELS[action], PRIMARY.has(action) ? "button primary" : "button");
          button.type = "button";
          button.addEventListener("click", () => void run(actions[action]));
          row.append(button);
        }
        parts.push(row);
      }
      content.replaceChildren(...parts);
      if (hadFocus) content.querySelector("button")?.focus();
    }

    async function check(announce) {
      try {
        render(await status());
        if (announce && screen === "pending") feedback.textContent = "De koppeling is nog niet bevestigd. Probeer het na de volgende controle opnieuw.";
        else if (announce) feedback.textContent = "Status bijgewerkt.";
      } catch {
        if (!screen) render("error");
        feedback.textContent = "Controleren lukte niet. Probeer het opnieuw.";
      }
    }

    const actions = {
      check: () => check(true),
      async enable() {
        try {
          render(await enable());
        } catch {
          await check(false);
          if (screen === "off") feedback.textContent = "Aanzetten lukte niet. Probeer het opnieuw en kies Sta toe als je telefoon daarom vraagt.";
        }
      },
      async copy() {
        try {
          await copy();
          feedback.textContent = "Koppelcode gekopieerd. Plak hem in het geheim WEB_PUSH op GitHub.";
        } catch {
          feedback.textContent = "Kopiëren lukte niet. Probeer het opnieuw.";
        }
      },
      async disable() {
        try {
          render(await disable());
          feedback.textContent = "Meldingen staan uit op dit apparaat. Verwijder ook het geheim WEB_PUSH op GitHub.";
        } catch {
          feedback.textContent = "Uitzetten lukte niet. Probeer het opnieuw.";
        }
      },
      async reset() {
        try {
          render(await disable());
          feedback.textContent = "De oude koppeling is gewist. Tik nu op Meldingen aanzetten.";
        } catch {
          feedback.textContent = "Opnieuw instellen lukte niet. Probeer het opnieuw.";
        }
      },
    };

    async function run(action) {
      if (busy) return;
      busy = true;
      feedback.textContent = "";
      try {
        // Call at once: permission and clipboard requests need the user's tap.
        await action();
      } finally {
        busy = false;
      }
    }

    void run(() => check(false));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
