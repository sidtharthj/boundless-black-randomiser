"""
Soul Link Nuzlocke tracker server (Python standard library only).

  python -m tracker.server --rom "My randomized BB2.nds" [--port 8765] [--password secret]

Then share the URL (e.g. via VS Code / Antigravity port forwarding, set to Public).
"""
import argparse
import hmac
import json
import os
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from . import gamedata, soullink
from .savefile import parse_save, SaveError

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
ICON = os.path.join(HERE, "..", "assets", "icon.png")
MAX_UPLOAD = 1_100_000
MAX_JSON = 64_000
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".png": "image/png"}


class Tracker:
    def __init__(self, rom, state_path, password, players):
        self.gd = gamedata.load(rom)
        self.state_path = state_path
        self.password = password or ""
        self.lock = threading.Lock()
        if os.path.exists(state_path):
            with open(state_path, encoding="utf-8") as f:
                self.state = soullink.migrate(json.load(f))
        else:
            self.state = soullink.new_state(players)
        self._view, self._view_rev = None, None
        # public subset of game data for the page. No encounter tables: the
        # tracker is spoiler-free, so they never leave the host.
        gd = self.gd
        self.public_gd = json.dumps({
            "species": {k: {"name": v["name"], "dex": v["dex"]} for k, v in gd["species"].items()},
            "rom_crc": gd["rom_crc"],
        }, ensure_ascii=False).encode("utf-8")

    def growth_of(self, sp):
        return self.gd["species"].get(str(sp), {}).get("growth", 0)

    def save(self):
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False)
        os.replace(tmp, self.state_path)

    def view(self):
        with self.lock:
            if self._view_rev != self.state["rev"]:
                self._view = json.dumps(soullink.compute(self.state, self.gd), ensure_ascii=False).encode("utf-8")
                self._view_rev = self.state["rev"]
            return self._view, self.state["rev"]

    def change(self, fn):
        with self.lock:
            fn()
            self.save()


def make_handler(tr: Tracker):
    class Handler(BaseHTTPRequestHandler):
        server_version = "SoulLinkTracker/1.0"
        # HTTP/1.0 (the stdlib default) makes port-forwarding tunnels (VS Code /
        # dev tunnels) drop the page's fetch() calls while the initial load still
        # works, so the app renders empty. 1.1 + keep-alive fixes that; every
        # response below already sends Content-Length, so framing stays correct.
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # quieter console
            if "/api/state" not in (args[0] if args else ""):
                sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

        # -- helpers
        def send(self, code, body=b"", ctype="application/json; charset=utf-8", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def error(self, code, msg):
            self.send(code, json.dumps({"error": msg}).encode())

        def authed(self):
            if not tr.password:
                return True
            got = self.headers.get("X-Room-Key", "")
            return hmac.compare_digest(got.encode(), tr.password.encode())

        def body(self, limit):
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > limit:
                raise ValueError("request too large" if n > limit else "empty request")
            return self.rfile.read(n)

        def player_arg(self, q):
            try:
                p = int(q.get("player", ["-1"])[0])
            except ValueError:
                p = -1
            if not 0 <= p < len(tr.state["players"]):
                raise ValueError("unknown player")
            return p

        # -- routes
        def do_GET(self):
            url = urlparse(self.path)
            path = url.path
            if path in ("/", "/index.html"):
                return self.static("index.html")
            if path.startswith("/static/"):
                return self.static(path[len("/static/"):])
            if path in ("/favicon.ico", "/icon.png"):
                with open(ICON, "rb") as f:
                    return self.send(200, f.read(), "image/png")
            if not path.startswith("/api/"):
                return self.error(404, "not found")
            if not self.authed():
                return self.error(401, "wrong or missing room password")
            if path == "/api/gamedata":
                return self.send(200, tr.public_gd)
            if path == "/api/state":
                body, rev = tr.view()
                since = parse_qs(url.query).get("since", [""])[0]
                if since == str(rev):
                    return self.send(200, json.dumps({"rev": rev, "unchanged": True}).encode())
                return self.send(200, body)
            return self.error(404, "not found")

        def static(self, name):
            full = os.path.realpath(os.path.join(STATIC, name))
            if not full.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(full):
                return self.error(404, "not found")
            with open(full, "rb") as f:
                self.send(200, f.read(), CONTENT_TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))

        def do_POST(self):
            url = urlparse(self.path)
            if not self.authed():
                return self.error(401, "wrong or missing room password")
            q = parse_qs(url.query)
            try:
                if url.path == "/api/upload":
                    p = self.player_arg(q)
                    data = self.body(MAX_UPLOAD)
                    parsed = parse_save(data, tr.growth_of)
                    name = os.path.basename(q.get("name", ["save.sav"])[0])[:80]
                    tr.change(lambda: soullink.upload(tr.state, tr.gd, p, parsed, name))
                    return self.send(200, json.dumps({"ok": True, "trainer": parsed["trainer"]}).encode())
                req = json.loads(self.body(MAX_JSON) or b"{}")
                if url.path == "/api/action":
                    return self.action(req)
                if url.path == "/api/settings":
                    return self.settings(req)
                if url.path == "/api/newrun":
                    tr.change(lambda: soullink.new_run(tr.state, tr.gd, str(req.get("reason", ""))[:200]))
                    return self.send(200, b'{"ok": true}')
                if url.path == "/api/reset":
                    tr.change(lambda: soullink.reset(tr.state))
                    return self.send(200, b'{"ok": true}')
                return self.error(404, "not found")
            except SaveError as e:
                return self.error(400, str(e))
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
                return self.error(400, f"bad request: {e}")

        def action(self, req):
            kind, p = req.get("type"), int(req.get("player", -1))
            if not 0 <= p < len(tr.state["players"]):
                raise ValueError("unknown player")
            m = tr.state["manual"]

            def apply(s):
                pid, route = str(req.get("pid", "")), str(req.get("route", ""))[:80]
                if kind == "dead":
                    m["dead"][f"{p}:{pid}"] = True
                    m["alive"].pop(f"{p}:{pid}", None)
                elif kind == "alive":
                    m["dead"].pop(f"{p}:{pid}", None)
                    m["alive"][f"{p}:{pid}"] = True
                elif kind == "missed":
                    m["missed"][f"{p}:{route}"] = True
                elif kind == "unmissed":
                    m["missed"].pop(f"{p}:{route}", None)
                elif kind == "pick":
                    m["pick"][f"{p}:{route}"] = int(pid)
                elif kind == "clear":
                    s["players"][p] = soullink.new_player()
                else:
                    raise ValueError("unknown action")
            tr.change(lambda: soullink.mutate(tr.state, tr.gd, apply))
            self.send(200, b'{"ok": true}')

        def settings(self, req):
            def apply(s):
                st = s["settings"]
                if "players" in req:
                    names = [str(x)[:24] or f"Player {i + 1}" for i, x in enumerate(req["players"])][:8]
                    while len(s["players"]) < len(names):
                        s["players"].append(soullink.new_player())
                    del s["players"][len(names):]
                    st["players"] = names
                if "graveyard" in req:
                    st["graveyard"] = str(req["graveyard"])[:20]
            tr.change(lambda: soullink.mutate(tr.state, tr.gd, apply))
            self.send(200, b'{"ok": true}')

    return Handler


HOST_CONFIG = os.path.join(HERE, "data", "host.json")


def ask_host_settings(rom, password, have_password_flag):
    """Double-click friendly: remember the ROM/password, ask for them on first run."""
    cfg = {}
    if os.path.exists(HOST_CONFIG):
        with open(HOST_CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
    rom = rom or cfg.get("rom")
    if not rom or not os.path.isfile(rom):
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        rom = filedialog.askopenfilename(title="Pick the randomized Boundless Black 2 ROM everyone is playing",
                                         filetypes=[("NDS ROM", "*.nds")])
        root.destroy()
        if not rom:
            sys.exit("No ROM chosen.")
    if not have_password_flag:
        password = cfg.get("password", "")
        if "password" not in cfg:
            password = input("Room password for your friends (leave empty for none): ").strip()
    os.makedirs(os.path.dirname(HOST_CONFIG), exist_ok=True)
    with open(HOST_CONFIG, "w", encoding="utf-8") as f:
        json.dump({"rom": rom, "password": password}, f)
    return rom, password


def main(argv=None):
    ap = argparse.ArgumentParser(description="Soul Link Nuzlocke tracker for Boundless Black 2")
    ap.add_argument("--rom", help="the randomized .nds everyone is playing (asked for and remembered if omitted)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1", help="127.0.0.1 is enough for port forwarding")
    ap.add_argument("--password", default=os.environ.get("SOULLINK_PASSWORD", ""),
                    help="room password friends must enter (recommended for public links)")
    ap.add_argument("--players", type=int, default=3)
    ap.add_argument("--state", default=os.path.join(HERE, "data", "state.json"))
    a = ap.parse_args(argv)
    os.makedirs(os.path.dirname(a.state), exist_ok=True)
    if not a.rom:
        a.rom, a.password = ask_host_settings(a.rom, a.password,
                                              "--password" in (argv or sys.argv) or "SOULLINK_PASSWORD" in os.environ)
    print("Loading game data from the ROM...", flush=True)
    tr = Tracker(a.rom, a.state, a.password, a.players)
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(tr))
    print(f"Soul Link tracker running: http://localhost:{a.port}  "
          f"(password {'ON' if a.password else 'OFF'})", flush=True)
    print("Forward this port (set it to Public) and send your friends the link. Ctrl+C to stop.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
