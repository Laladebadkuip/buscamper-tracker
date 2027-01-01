"""Buscamper Tracker on your own computer: python server.py, then open http://localhost:8643

Only this computer can reach it. The address and formats are described in docs/contract.md."""
import argparse
import json
import sys
import threading
import time
import traceback
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import collect
from store import Store

HERE = Path(__file__).resolve().parent
PORT = 8643
MAX_BODY = 2_000_000


class Tracker:
    """Runs the collector, one check at a time, and guards config.json."""

    def __init__(self, data_dir, sources=None, facts=None, run=collect.run):
        self.data = Path(data_dir)
        if sources is None or facts is None:
            sources, facts = collect.load_modules()
        self.sources, self.facts, self._run = sources, facts, run
        self._busy, self._config_lock = threading.Lock(), threading.Lock()

    @property
    def refreshing(self):
        return self._busy.locked()

    def refresh(self, now_please=False):
        """Starts a check in the background. Returns False when one is already running."""
        if not self._busy.acquire(blocking=False):
            return False

        def work():
            try:
                self._run(self.data, now_please=now_please, sources=self.sources, facts=self.facts)
            except Exception:
                traceback.print_exc()
            finally:
                self._busy.release()
        threading.Thread(target=work, daemon=True).start()
        return True

    def due(self):
        with Store(self.data / "tracker.db") as store:
            return collect.refresh_due(collect.load_config(self.data), store, time.time())

    def prepare(self):
        """The dashboard needs a state.json before the first scan is finished."""
        self.data.mkdir(parents=True, exist_ok=True)
        if not (self.data / "state.json").exists():
            with Store(self.data / "tracker.db") as store:
                collect.export(self.data, store, collect.load_config(self.data), self.sources, time.time())

    def state(self):
        self.prepare()
        state = json.loads((self.data / "state.json").read_text("utf-8"))
        cfg = collect.load_config(self.data)        # saved settings show at once, not after the next scan
        return dict(state, config=cfg, interval=cfg["interval"], limits=cfg["limits"])

    def save_config(self, new):
        """Settings that are left out keep their value. Raises ValueError on a wrong one."""
        if not isinstance(new, dict):
            raise ValueError("Instellingen: moet een object zijn")
        with self._config_lock:
            merged = collect.load_config(self.data)
            for key, value in new.items():
                both = key in ("limits", "defaults") and isinstance(value, dict)
                merged[key] = {**merged[key], **value} if both else value
            cfg = collect.clean_config(merged)
            collect.write_json(self.data / "config.json", cfg, indent=2)
        return cfg

    def schedule(self, stop, every=10):
        while True:
            try:
                if not self.refreshing and self.due():
                    self.refresh()
            except Exception:
                traceback.print_exc()
            if stop.wait(every):
                return


def no_constant(name):
    raise ValueError(name)


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript",
                      ".css": "text/css", ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json"}
    tracker, static = None, HERE / "static"     # set by make_server

    def __init__(self, *args, **kw):
        super().__init__(*args, directory=str(self.static), **kw)

    def log_message(self, *args):
        pass

    def end_headers(self):
        private = getattr(self, "path", "").startswith(("/api/", "/data/"))
        self.send_header("Cache-Control", "no-store" if private else "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def refuse(self, status, message):
        self.send_json({"error": message}, status)

    def allowed(self, write=False):
        """Other websites in the same browser must not reach this server, also not through a renamed host."""
        port = self.server.server_address[1]
        hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
        origin = self.headers.get("Origin")
        good = (self.headers.get("Host") or "").lower() in hosts
        if write:
            good = (good and (origin is None or origin.lower() in {f"http://{h}" for h in hosts})
                    and self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none"))
        if not good:
            self.refuse(403, "Alleen het dashboard op deze computer mag dit")
        return good

    def body(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            size = -1
        if not 0 <= size <= MAX_BODY:
            raise ValueError("Ongeldige grootte")
        return self.rfile.read(size)

    def do_GET(self):
        if not self.allowed():
            return
        path = urlsplit(self.path).path
        if path == "/api/status":
            self.send_json({"refreshing": self.tracker.refreshing})
        elif path == "/data/state.json":
            try:
                self.send_json(self.tracker.state())
            except (OSError, ValueError):
                self.refuse(503, "De gegevens zijn nog niet klaar")
        elif path.startswith(("/api/", "/data/")) or not self.in_static():
            self.refuse(404, "Niet gevonden")
        elif self.command == "HEAD":
            super().do_HEAD()
        else:
            super().do_GET()

    do_HEAD = do_GET

    def in_static(self):
        """Only files inside static/, after following links. Never a folder listing."""
        try:
            root, file = self.static.resolve(), Path(self.translate_path(self.path)).resolve()
            return file.is_relative_to(root) and (file.is_file() or urlsplit(self.path).path == "/" and (root / "index.html").is_file())
        except (OSError, ValueError):
            return False

    def do_POST(self):
        if not self.allowed(write=True):
            return
        if urlsplit(self.path).path != "/api/refresh":
            return self.refuse(404, "Niet gevonden")
        try:
            self.body()
        except ValueError as e:
            return self.refuse(400, str(e))
        self.send_json({"ok": True, "started": self.tracker.refresh(now_please=True), "refreshing": True})

    def do_PUT(self):
        if not self.allowed(write=True):
            return
        if urlsplit(self.path).path != "/api/config":
            return self.refuse(404, "Niet gevonden")
        if self.headers.get_content_type() != "application/json":
            return self.refuse(415, "Stuur de instellingen als JSON")
        try:
            new = json.loads(self.body(), parse_constant=no_constant)
        except (ValueError, RecursionError):
            return self.refuse(400, "De instellingen zijn niet leesbaar")
        try:
            self.send_json({"ok": True, "config": self.tracker.save_config(new)})
        except ValueError as e:
            self.refuse(400, str(e))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let a second copy silently share the port.
    allow_reuse_address = sys.platform != "win32"


def make_server(tracker, port=PORT, static=HERE / "static"):
    return Server(("127.0.0.1", port), type("TrackerHandler", (Handler,), {"tracker": tracker, "static": Path(static)}))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Buscamper Tracker on this computer")
    ap.add_argument("--open", action="store_true", help="open the dashboard in the browser")
    args = ap.parse_args(argv)
    address = f"http://localhost:{PORT}"
    tracker = Tracker(HERE / "data")
    try:
        srv = make_server(tracker)
    except OSError:
        print(f"Poort {PORT} is al in gebruik. Waarschijnlijk draait Buscamper Tracker al: {address}")
        if args.open:
            webbrowser.open(address)
        return 1
    tracker.prepare()
    stop = threading.Event()
    threading.Thread(target=tracker.schedule, args=(stop,), daemon=True).start()
    print(f"Buscamper Tracker staat klaar op {address}  (stoppen met Ctrl+C)")
    if args.open:
        webbrowser.open(address)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
