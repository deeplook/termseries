"""HTTP source viewer with explicit input reloads and refreshes."""

from __future__ import annotations

import json
import re
import shlex
import socket
import webbrowser
from collections.abc import Callable
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit


class ViewerServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR permits another listener to take over this port.
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(
    render: Callable[[list[str]], str],
    symbols: list[str],
    *,
    port: int = 0,
    host: str = "127.0.0.1",
    source: str = "yahoo",
    view: Callable[[list[str], dict[str, Any]], dict[str, Any]] | None = None,
    refresh: Callable[[list[str]], str] | None = None,
) -> HTTPServer:
    """Create a server (loopback by default); callers own its lifecycle."""

    class Handler(BaseHTTPRequestHandler):
        def write_body(self, body: bytes) -> None:
            with suppress(BrokenPipeError, ConnectionResetError):
                self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urlsplit(self.path)
            if parsed.path == "/":
                from html import escape

                target = "/chart?" + urlencode(parse_qs(parsed.query), doseq=True)
                body = (
                    "<!doctype html><html><head><meta name='viewport' "
                    "content='width=device-width,initial-scale=1'>"
                    "<title>Termseries live viewer</title></head>"
                    "<body style='margin:0;font:16px system-ui'>"
                    "<p id='loading' style='padding:24px'>"
                    "Loading source data and preparing charts…</p>"
                    "<iframe title='Termseries chart controls' "
                    "style='border:0;width:100%;height:100vh;display:none' "
                    "onload=\"this.style.display='block';"
                    "document.getElementById('loading').hidden=true\" "
                    "src='" + escape(target, quote=True) + "'></iframe></body></html>"
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.write_body(body)
                return
            if parsed.path not in ("/chart", "/view"):
                self.send_error(404)
                return
            query = parse_qs(parsed.query)
            try:
                if "items" in query:
                    selected = json.loads(query["items"][0])
                elif "inputs" in query:
                    text = query["inputs"][0]
                    selected = (
                        re.split(r"[,\s]+", text.strip())
                        if source == "yahoo"
                        else shlex.split(text)
                    )
                elif "symbols" in query and source == "yahoo":
                    selected = re.split(r"[,\s]+", query["symbols"][0].strip())
                else:
                    selected = list(symbols)
                if (
                    not isinstance(selected, list)
                    or not selected
                    or len(selected) > 20
                    or any(
                        not isinstance(name, str) or not name.strip() or "\x00" in name
                        for name in selected
                    )
                ):
                    raise ValueError(
                        "Enter 1–20 source inputs; quote names containing spaces."
                    )
                if source == "yahoo":
                    selected = [name.strip().upper() for name in selected]
                    if any(
                        not re.fullmatch(r"[A-Z0-9^=._-]{1,40}", name)
                        for name in selected
                    ):
                        raise ValueError(
                            "Enter valid Yahoo symbols separated by commas or spaces."
                        )
                if parsed.path == "/view":
                    if view is None:
                        raise ValueError("Live views are unavailable.")
                    state = json.loads(parse_qs(parsed.query).get("state", ["{}"])[0])
                    if not isinstance(state, dict):
                        raise ValueError("Expected a view configuration.")
                    body = json.dumps(
                        view(list(dict.fromkeys(selected)), state), allow_nan=False
                    ).encode()
                else:
                    callback = (
                        refresh if query.get("refresh") == ["1"] and refresh else render
                    )
                    body = callback(list(dict.fromkeys(selected))).encode()
                self.send_response(200)
                self.send_header(
                    "Content-Type",
                    "application/json"
                    if parsed.path == "/view"
                    else "text/html; charset=utf-8",
                )
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.write_body(body)
            except (ValueError, RuntimeError, OSError) as exc:
                from html import escape

                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.write_body(
                    (
                        "<h1>Could not load source data</h1><p>"
                        + escape(str(exc))
                        + "</p><p>Use your browser’s Back button "
                        "to correct the source inputs.</p>"
                    ).encode()
                )

        def log_message(self, format: str, *args: object) -> None:
            pass

    return ViewerServer((host, port), Handler)


def serve_viewer(
    render: Callable[[list[str]], str],
    symbols: list[str],
    open_browser: bool,
    *,
    quiet: bool = False,
    port: int = 0,
    host: str = "127.0.0.1",
    source: str = "yahoo",
    view: Callable[[list[str], dict[str, Any]], dict[str, Any]] | None = None,
    refresh: Callable[[list[str]], str] | None = None,
    opener: Callable[[str], object] | None = None,
) -> None:
    """Serve until Ctrl-C at the requested bind address.

    *opener* shows the URL somewhere other than in the default browser.
    """
    with make_server(
        render, symbols, port=port, host=host, view=view, source=source, refresh=refresh
    ) as server:
        browser_host = "127.0.0.1" if host == "0.0.0.0" else host
        url = f"http://{browser_host}:{server.server_port}/"
        if not quiet:
            print(f"Listening on {host}:{server.server_port}", flush=True)
            print(f"Termseries viewer: {url} (Ctrl-C to stop)", flush=True)
        if opener is not None:
            # It may wait for the page, which needs the server to be running.
            Thread(target=opener, args=(url,), daemon=True).start()
        elif open_browser:
            webbrowser.open(url)
        with suppress(KeyboardInterrupt):
            server.serve_forever()
