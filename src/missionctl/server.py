"""Local HTTP server: the status page, a JSON API and live updates (Member C).

Standard library only (http.server); live updates use Server-Sent Events, so
the page updates without reload and without any JavaScript library or network.
Listens on 127.0.0.1 by default.

  GET  /                     status page
  GET  /api/state            everything the page shows (JSON)
  GET  /api/events           Server-Sent Events: run / progress / batch / envs
  GET  /api/log?run=ID&offset=N   new log text from byte offset N
  GET  /api/artifact?env=E&i=K    a CSV artifact (kill matrix, coverage) as rows
  POST /api/run              {"all": true} or {"items": [{"env","test","seeds","plusargs"}]}
  POST /api/stop             {"run": ID} or {"all": true}
  POST /api/tests            add a test: {"env","name","base","seeds","plusargs"}
  POST /api/tests/delete     {"env","name"}
  POST /api/reload           re-read the manifests folder (new environments appear)
"""
from __future__ import annotations

import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from .board import Board, BoardError

WEB = Path(__file__).resolve().parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}


def make_handler(board: Board):
    class Handler(BaseHTTPRequestHandler):
        server_version = "missionctl/1.0"

        def log_message(self, fmt: str, *args: Any) -> None:  # keep the console quiet
            pass

        # ---------------------------------------------------------- helpers
        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: Any) -> None:
            self._send(code, json.dumps(obj).encode(), "application/json")

        def _body(self) -> Dict[str, Any]:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 1_000_000:
                raise BoardError("request too large")
            raw = self.rfile.read(n) if n else b"{}"
            try:
                data = json.loads(raw or b"{}")
            except ValueError:
                raise BoardError("body is not JSON")
            if not isinstance(data, dict):
                raise BoardError("body must be a JSON object")
            return data

        # ---------------------------------------------------------- GET
        def do_GET(self) -> None:  # noqa: N802
            u = urlparse(self.path)
            q = parse_qs(u.query)
            try:
                if u.path in ("/", "/index.html"):
                    return self._static("index.html")
                if u.path.startswith("/static/"):
                    return self._static(u.path[len("/static/"):])
                if u.path == "/api/state":
                    return self._json(200, board.snapshot())
                if u.path == "/api/events":
                    return self._sse()
                if u.path == "/api/log":
                    return self._log(q.get("run", [""])[0], int(q.get("offset", ["0"])[0] or 0))
                if u.path == "/api/artifact":
                    return self._json(200, board.artifact(q.get("env", [""])[0], int(q.get("i", ["0"])[0])))
                if u.path == "/api/validator":
                    return self._send(200, board.validator_text.encode(), "text/plain; charset=utf-8")
                return self._json(404, {"error": "not found"})
            except BoardError as e:
                return self._json(400, {"error": str(e)})
            except (BrokenPipeError, ConnectionResetError):
                return None
            except ValueError as e:
                return self._json(400, {"error": f"bad request: {e}"})

        def _static(self, name: str) -> None:
            p = (WEB / name).resolve()
            if WEB not in p.parents or not p.is_file():
                return self._json(404, {"error": "not found"})
            self._send(200, p.read_bytes(), TYPES.get(p.suffix, "application/octet-stream"))

        def _log(self, rid: str, offset: int) -> None:
            rec = board.runs.get(rid)
            if rec is None:
                raise BoardError("unknown run")
            text, new_off = "", offset
            if rec.get("log"):
                try:
                    with open(rec["log"], "rb") as fh:
                        fh.seek(max(0, offset))
                        chunk = fh.read(256 * 1024)
                    text = chunk.decode("utf-8", "replace")
                    new_off = offset + len(chunk)
                except OSError:
                    pass
            done = rec["state"] in ("passed", "failed", "timed_out", "error")
            self._json(200, {"run": rid, "offset": new_off, "text": text, "done": done, "state": rec["state"]})

        def _sse(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            q = board.broker.subscribe()
            try:
                self.wfile.write(b"retry: 1000\n: hello\n\n")
                self.wfile.flush()
                while True:
                    try:
                        ev = q.get(timeout=10.0)
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")  # keeps proxies and the browser connection alive
                        self.wfile.flush()
                        continue
                    data = json.dumps(ev, separators=(",", ":"))
                    self.wfile.write(f"id: {ev['seq']}\nevent: {ev['type']}\ndata: {data}\n\n".encode())
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                board.broker.unsubscribe(q)

        # ---------------------------------------------------------- POST
        def do_POST(self) -> None:  # noqa: N802
            u = urlparse(self.path)
            try:
                body = self._body()
                if u.path == "/api/run":
                    if body.get("all"):
                        items = board.all_items()
                        label = "all"
                    else:
                        items = body.get("items") or []
                        label = str(body.get("label") or "selection")[:40]
                    return self._json(200, board.submit(items, label=label))
                if u.path == "/api/stop":
                    n = board.stop(run_id=body.get("run"), everything=bool(body.get("all")))
                    return self._json(200, {"stopped": n})
                if u.path == "/api/tests":
                    c = board.add_custom(body.get("env", ""), body.get("name", ""), body.get("base", ""),
                                         body.get("seeds"), body.get("plusargs"))
                    return self._json(200, c)
                if u.path == "/api/tests/delete":
                    board.remove_custom(body.get("env", ""), body.get("name", ""))
                    return self._json(200, {"ok": True})
                if u.path == "/api/reload":
                    return self._json(200, {"validator": board.reload()})
                return self._json(404, {"error": "not found"})
            except BoardError as e:
                return self._json(400, {"error": str(e)})
            except (BrokenPipeError, ConnectionResetError):
                return None

    return Handler


class Server:
    def __init__(self, board: Board, host: str = "127.0.0.1", port: int = 8765):
        self.board = board
        self.httpd = ThreadingHTTPServer((host, port), make_handler(board))
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.host = host
        self.thread: Optional[threading.Thread] = None

    def start(self) -> "Server":
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self

    def serve_forever(self) -> None:
        self.httpd.serve_forever()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"


def local_opener():
    """urllib opener that never goes through an HTTP proxy (the board is local)."""
    import urllib.request
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def wait_ready(url: str, timeout: float = 10.0) -> bool:
    op = local_opener()
    end = time.time() + timeout
    while time.time() < end:
        try:
            with op.open(url + "api/state", timeout=1.0) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(0.1)
    return False
