"""Serve FrameFlow's local browser interface."""

from __future__ import annotations

import argparse
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from urllib.parse import urlsplit

_HOST = "127.0.0.1"


class _FrameFlowServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_server(port: int = 0) -> _FrameFlowServer:
    """Create a loopback-only server for the packaged interface."""
    if not 0 <= port <= 65535:
        raise ValueError("Port must be between 0 and 65535.")

    page = files("frameflow.ui").joinpath("index.html").read_bytes()
    health = json.dumps({"status": "ok", "application": "FrameFlow"}).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            host = self.headers.get("Host", "").split(":", maxsplit=1)[0].lower()
            if host not in {"127.0.0.1", "localhost"}:
                self._respond(403, b"Forbidden\n", "text/plain; charset=utf-8")
                return

            route = urlsplit(self.path).path
            if route in ("/", "/index.html"):
                self._respond(200, page, "text/html; charset=utf-8")
            elif route == "/health":
                self._respond(200, health, "application/json; charset=utf-8")
            else:
                self._respond(404, b"Not found\n", "text/plain; charset=utf-8")

        def _respond(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; img-src 'self' blob: data:; "
                "style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                "connect-src 'none'; base-uri 'none'; form-action 'none'; "
                "frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    return _FrameFlowServer((_HOST, port), Handler)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="frameflow app",
        description="Open the local FrameFlow photo library.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Local port to use (default: choose an available port)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Print the local URL without opening a browser",
    )
    args = parser.parse_args(argv)

    try:
        server = create_server(args.port)
    except ValueError as error:
        parser.error(str(error))

    address = f"http://{_HOST}:{server.server_address[1]}/"
    print(f"FrameFlow is ready at {address}")
    print("Your photos stay in your browser. Press Ctrl+C to stop FrameFlow.")
    if not args.no_browser:
        webbrowser.open(address)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nFrameFlow stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
