#!/usr/bin/env python3
"""Serve only the bundled controller and catalog on IPv4 loopback."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import re


def resources(root):
    def load(filename):
        path = root / filename
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Expected a regular file at {filename}")
        return path.read_bytes()

    html = ("text/html; charset=utf-8", load("Phosphor.html"))
    catalog = load("packs/catalog.json")
    routes = {"/": html, "/Phosphor.html": html,
              "/packs/catalog.json": ("application/json", catalog)}
    for item in json.loads(catalog)["packs"]:
        name = item["file"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.vfdpack", name):
            raise ValueError("Invalid pack filename")
        routes["/packs/" + name] = ("application/octet-stream", load("packs/" + name))
    return routes


class Controller(BaseHTTPRequestHandler):
    def do_GET(self):
        address = "%s:%s" % self.server.server_address
        if self.headers.get_all("Host") != [address]:
            self.send_error(403)
            return
        route = self.server.routes.get(self.path.partition("?")[0])
        if not route:
            self.send_error(404)
            return
        content_type, data = route
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    do_HEAD = do_GET

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    try:
        assets = resources(Path(__file__).resolve().parent)
        with ThreadingHTTPServer(("127.0.0.1", 8080), Controller) as server:
            server.routes = assets
            print("Open http://127.0.0.1:8080/ in Chrome or Edge. Press Ctrl+C to stop.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError, KeyError) as error:
        raise SystemExit(f"Could not start the local server. {error}\nOpen Phosphor.html directly in Chrome or Edge.")
