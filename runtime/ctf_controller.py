"""Local HTTP control API for in-box CTF child management.

The controller runs in the parent's Python process (where Modal's ambient
identity lives). The CLI is a thin client, so it works over SSH in a Function
box and over a forwarded URL inside an HTB VM Sandbox.
"""

import atexit
import hmac
import json
import os
import secrets
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ENV_PATH = "/run/devbox/ctf.env"


class Controller:
    # Bind all interfaces: modal.forward reaches the container IP, not loopback.
    def __init__(self, parent_id, token, backend, *, host="0.0.0.0", port=0):
        self.parent_id = parent_id
        self.token = token
        self.backend = backend
        self.server = ThreadingHTTPServer((host, port), _Handler)
        self.server.controller = self
        self.thread = None

    @property
    def port(self):
        return self.server.server_port

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(
                target=self.server.serve_forever, name="ctf-controller", daemon=True
            )
            self.thread.start()
        return self

    def stop(self):
        if self.thread is not None:
            self.server.shutdown()
            self.thread.join(timeout=5)
            self.thread = None
        self.server.server_close()

    def handle(self, method, path, body, token):
        """Return `(status, payload)` for one JSON request."""
        if not hmac.compare_digest(str(token), self.token):
            return 401, {"error": {"message": "invalid controller token"}}
        parsed = urlparse(path)
        query = parse_qs(parsed.query)
        try:
            if method == "GET" and parsed.path == "/health":
                return 200, {"ok": True, "parent": self.parent_id}
            if method == "GET" and parsed.path == "/list":
                return 200, {"boxes": self.backend.list_children(self.parent_id)}
            if method == "GET" and parsed.path == "/info":
                return 200, {"box": self.backend.info(_one(query, "id"))}
            if method == "GET" and parsed.path == "/net":
                return 200, {"net": self.backend.net(_one(query, "id"))}
            if method == "POST" and parsed.path == "/spawn":
                return 201, {"box": self.backend.spawn(self.parent_id, body)}
            if method == "POST" and parsed.path == "/stop":
                return 200, {"box": self.backend.stop(_one(body, "id"))}
            if method == "POST" and parsed.path == "/exec":
                return 200, {"result": self.backend.exec_command(
                    _one(body, "id"), body.get("argv") or []
                )}
        except ValueError as error:
            return 400, {"error": {"message": str(error)}}
        except Exception as error:  # noqa: BLE001 - never leak a traceback to the CLI
            return 500, {"error": {"message": str(error)[:500]}}
        return 404, {"error": {"message": f"unknown route: {parsed.path}"}}


def _one(data, key):
    value = data.get(key)
    if isinstance(value, list):
        value = value[0] if value else None
    if not value:
        raise ValueError(f"{key} is required")
    return str(value)


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - stdlib naming
        self._route("GET")

    def do_POST(self):  # noqa: N802 - stdlib naming
        self._route("POST")

    def _route(self, method):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            body = {}
        if not isinstance(body, dict):
            body = {}
        status, payload = self.server.controller.handle(
            method, self.path, body, self.headers.get("X-CTF-Token", "")
        )
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):  # noqa: A002 - stdlib naming
        pass


def start_controller(parent_id=None, backend=None, *, env_path=ENV_PATH, cleanup=True):
    """Start the controller and write the CLI's connection file."""
    from runtime import ctf_boxes

    backend = backend or ctf_boxes
    parent_id = parent_id or os.environ.get("DEVBOX_NAME") or (
        "ctf-" + uuid.uuid4().hex[:8]
    )
    controller = Controller(parent_id, secrets.token_urlsafe(24), backend).start()

    os.makedirs(os.path.dirname(env_path), exist_ok=True)
    with open(env_path, "w", encoding="utf-8") as handle:
        handle.write(f"CTF_CTL_URL=http://127.0.0.1:{controller.port}\n")
        handle.write(f"CTF_CTL_TOKEN={controller.token}\n")
        handle.write(f"CTF_PARENT_ID={parent_id}\n")
    os.chmod(env_path, 0o600)

    if cleanup:
        def shutdown():
            try:
                backend.reap(parent_id)
            except Exception:  # noqa: BLE001 - shutdown must never raise
                pass
            controller.stop()

        atexit.register(shutdown)
    return controller
