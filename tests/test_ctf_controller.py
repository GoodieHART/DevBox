"""Tests for the local CTF controller: token auth, routes and shutdown."""

import http.client
import json

import pytest

import runtime.ctf_controller as controller


class FakeBackend:
    def __init__(self):
        self.calls = []

    def list_children(self, parent_id):
        self.calls.append(("list", parent_id))
        return [{"id": "child-1", "parent_id": parent_id}]

    def info(self, child_id):
        self.calls.append(("info", child_id))
        return {"id": child_id, "status": "running"}

    def net(self, child_id):
        self.calls.append(("net", child_id))
        return {"interfaces": "eth0"}

    def spawn(self, parent_id, options):
        self.calls.append(("spawn", parent_id))
        return {"id": "child-1", "parent_id": parent_id, **options}

    def stop(self, child_id):
        self.calls.append(("stop", child_id))
        return {"id": child_id, "status": "stopped"}

    def exec_command(self, child_id, argv):
        self.calls.append(("exec", child_id))
        return {"exit_code": 0, "stdout": " ".join(argv), "stderr": ""}

    def reap(self, parent_id):
        self.calls.append(("reap", parent_id))
        return []


@pytest.fixture
def running():
    server = controller.Controller("parent-1", "secret", FakeBackend()).start()
    yield server
    server.stop()


def test_handle_rejects_a_wrong_token(running):
    status, payload = running.handle("GET", "/health", {}, "wrong")
    assert status == 401
    assert "invalid controller token" in payload["error"]["message"]


@pytest.mark.parametrize(("method", "path", "body", "status", "key"), [
    ("GET", "/health", {}, 200, "ok"),
    ("GET", "/list", {}, 200, "boxes"),
    ("GET", "/info?id=child-1", {}, 200, "box"),
    ("GET", "/net?id=child-1", {}, 200, "net"),
    ("POST", "/spawn", {"kind": "toolbox"}, 201, "box"),
    ("POST", "/stop", {"id": "child-1"}, 200, "box"),
    ("POST", "/exec", {"id": "child-1", "argv": ["echo", "hi"]}, 200, "result"),
])
def test_handle_routes(running, method, path, body, status, key):
    actual, payload = running.handle(method, path, body, "secret")
    assert actual == status
    assert key in payload


def test_handle_reports_missing_id_and_unknown_route(running):
    assert running.handle("GET", "/info", {}, "secret")[0] == 400
    assert running.handle("GET", "/missing", {}, "secret")[0] == 404


def test_http_layer_reads_the_token_header(running):
    connection = http.client.HTTPConnection("127.0.0.1", running.port, timeout=5)
    try:
        connection.request("GET", "/health", headers={"X-CTF-Token": "secret"})
        response = connection.getresponse()
        assert response.status == 200
        assert json.loads(response.read())["parent"] == "parent-1"
        connection.request("GET", "/health", headers={"X-CTF-Token": "wrong"})
        assert connection.getresponse().status == 401
    finally:
        connection.close()


def test_start_controller_writes_env_and_reaps(tmp_path, monkeypatch):
    shutdowns = []
    monkeypatch.setattr(controller.atexit, "register", shutdowns.append)
    backend = FakeBackend()
    env_path = tmp_path / "ctf.env"
    server = controller.start_controller(
        "parent-1", backend, env_path=str(env_path), cleanup=True
    )
    try:
        values = dict(line.split("=", 1) for line in env_path.read_text().splitlines())
        assert values["CTF_PARENT_ID"] == "parent-1"
        assert values["CTF_CTL_URL"].startswith("http://127.0.0.1:")
        assert values["CTF_CTL_TOKEN"]
        assert env_path.stat().st_mode & 0o777 == 0o600
    finally:
        server.stop()
    shutdowns[0]()
    assert ("reap", "parent-1") in backend.calls


def test_controller_binds_all_interfaces_for_modal_forward():
    server = controller.Controller("parent-1", "secret", FakeBackend())
    try:
        assert server.server.server_address[0] == "0.0.0.0"
    finally:
        server.server.server_close()
