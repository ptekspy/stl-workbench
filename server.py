"""Serve the local workbench using only the Python standard library."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript; charset=utf-8",
        ".json": "application/json",
        ".stl": "model/stl",
        ".obj": "text/plain",
        ".3mf": "model/3mf",
        ".glb": "model/gltf-binary",
        ".step": "application/step",
    }

    def translate_path(self, path):
        decoded = unquote(urlsplit(path).path)
        base = ROOT / "models" if decoded.startswith("/models/") else ROOT / "web"
        relative = decoded[len("/models/"):] if decoded.startswith("/models/") else decoded.lstrip("/")
        target = (base / (relative or "index.html")).resolve()
        if not target.is_relative_to(base.resolve()) or any(p.startswith(".") for p in Path(relative).parts):
            return str(ROOT / "__not_served__")
        return str(target)

    def list_directory(self, path):
        self.send_error(404, "Directory listing is disabled")
        return None

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; worker-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        super().end_headers()

    def log_message(self, format, *args):
        # User-supplied filenames are never written to a request log.
        pass


def main():
    parser = argparse.ArgumentParser(description="Run the offline STL Workbench.")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    with ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, directory=str(ROOT / "web"))) as server:
        print(f"STL Workbench: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
