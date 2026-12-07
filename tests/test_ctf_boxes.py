"""Unit tests for CTF child-box configuration, state and lifecycle.

Modal objects are replaced with in-memory fakes, so no credentials or network
access are needed. Matches the structural-test style used across this repo.
"""

import io

import pytest

import runtime.ctf_boxes as boxes


class FakeDict:
    DATA = {}

    @classmethod
    def from_name(cls, name, **kwargs):
        return cls(name)

    def __init__(self, name="test"):
        self.data = self.DATA.setdefault(name, {})

    def keys(self):
        return list(self.data)

    def get(self, key, default=None):
        return self.data.get(key, default)

    def put(self, key, value, **kwargs):
        self.data[key] = value
        return True


class FakeSecret:
    @classmethod
    def from_name(cls, name, **kwargs):
        return cls(name)

    def __init__(self, name):
        self.name = name

    def hydrate(self):
        return self


class FakeProcess:
    def __init__(self, stdout="", stderr=""):
        self.stdout = io.StringIO(stdout)
        self.stderr = io.StringIO(stderr)
        self._code = 0

    def poll(self):
        return None

    def wait(self):
        return self._code


class FakeFilesystem:
    def __init__(self):
        self.files = {}

    def write_text(self, text, path):
        self.files[path] = text

    def read_text(self, path):
        return self.files.get(path, "")


class FakeTunnel:
    unencrypted_host = "tunnel.modal.host"
    unencrypted_port = 41234


class FakeSandbox:
    CREATED = []
    BY_ID = {}

    @classmethod
    def create(cls, *args, **kwargs):
        sandbox = cls(kwargs)
        cls.CREATED.append(sandbox)
        cls.BY_ID[sandbox.object_id] = sandbox
        return sandbox

    @classmethod
    def from_id(cls, sandbox_id):
        return cls.BY_ID[sandbox_id]

    def __init__(self, kwargs):
        self.kwargs = kwargs
        self.object_id = f"sb-{len(self.CREATED) + 1}"
        self.filesystem = FakeFilesystem()
        self.tags = {}
        self.terminated = False

    def exec(self, *args, **kwargs):
        if len(args) > 2 and "printf" in str(args[2]):
            return FakeProcess(
                "==interfaces==\neth0 10.0.0.2/16\n"
                "==routes==\ndefault via 10.0.0.1\n"
                "==links==\n2: eth0: UP\n"
                "==ports==\n22 LISTEN\n"
                "==tun==\ncrw-rw-rw- /dev/net/tun\n"
            )
        return FakeProcess()

    def tunnels(self, timeout=50):
        ports = set(self.kwargs.get("unencrypted_ports") or [])
        return {port: FakeTunnel() for port in ports if port in (22, 4096, 3389)}

    def set_tags(self, tags, **kwargs):
        self.tags.update(tags)

    def terminate(self, wait=False):
        self.terminated = True

    def poll(self):
        return None


class FakeApp:
    @classmethod
    def lookup(cls, *args, **kwargs):
        return object()


class FakeVolume:
    @classmethod
    def from_name(cls, *args, **kwargs):
        return object()


@pytest.fixture
def fake_modal(monkeypatch):
    FakeDict.DATA.clear()
    FakeSandbox.CREATED.clear()
    FakeSandbox.BY_ID.clear()
    monkeypatch.setattr(boxes.modal, "Dict", FakeDict)
    monkeypatch.setattr(boxes.modal, "Secret", FakeSecret)
    monkeypatch.setattr(boxes.modal, "Sandbox", FakeSandbox)
    monkeypatch.setattr(boxes.modal, "App", FakeApp)
    monkeypatch.setattr(boxes.modal, "Volume", FakeVolume)
    monkeypatch.setattr(boxes, "_image_for", lambda kind: f"image:{kind}")
    boxes.set_state_for_testing(None)
    yield
    boxes.set_state_for_testing(None)


def test_resolve_config_defaults():
    cfg = boxes.resolve_config({})
    assert cfg["kind"] == "toolbox"
    assert cfg["profile"] == "small"
    assert cfg["network"] == "both"
    assert cfg["networks"] == ["labs", "starting-point"]
    assert (cfg["cpu"], cfg["memory"], cfg["gpu"]) == (0.5, 1024, None)
    assert (cfg["timeout"], cfg["idle"]) == (1800, 900)
    assert cfg["tailscale"] == "auto"
    assert cfg["volume"] is True
    assert cfg["packages"] == []


def test_module_does_not_shadow_builtins():
    """A module-level `list()` once broke resolve_config and reap."""
    assert getattr(boxes, "list", None) is None
    assert callable(boxes.list_children)


@pytest.mark.parametrize("options", [
    {"profile": "unknown"},
    {"cpu": 0.1},
    {"memory": 64},
    {"timeout": 90000},
    {"idle": 4000},
    {"gpu": "nope"},
    {"network": "bad"},
    {"packages": ["rm -rf /"]},
    {"packages": ["xmrig"]},
])
def test_resolve_config_rejects_bad_options(options):
    with pytest.raises(ValueError):
        boxes.resolve_config(options)


def test_resolve_config_cpu_only_rejects_gpu(monkeypatch):
    monkeypatch.setenv("DEVBOX_CPU_ONLY", "1")
    with pytest.raises(ValueError, match="CPU_ONLY"):
        boxes.resolve_config({"profile": "gpu-t4"})


def test_spawn_creates_vm_sandbox_and_publishes_record(fake_modal):
    record = boxes.spawn("parent-1", {"name": "Recon One"})
    sandbox = FakeSandbox.CREATED[0]
    assert sandbox.kwargs["runtime"] == "vm"
    assert sandbox.kwargs["cpu"] == 0.5
    assert sandbox.kwargs["memory"] == 1024
    assert sandbox.kwargs["unencrypted_ports"] == [22]
    assert len(sandbox.kwargs["secrets"]) == 4  # ssh, two VPNs, optional Tailscale
    assert "/data" in sandbox.kwargs["volumes"]
    assert sandbox.filesystem.files["/run/ctf-child.sh"].startswith("#!/bin/sh")
    assert "openvpn" in sandbox.filesystem.files["/run/ctf-child.sh"]
    assert record["status"] == "running"
    assert record["connections"]["ssh"].startswith("ssh root@")
    assert record["name"] == "recon-one"
    assert sandbox.tags["devbox-ctf-parent"] == "parent-1"


def test_spawn_no_network_or_volume(fake_modal):
    record = boxes.spawn("parent-1", {"network": "none", "volume": False})
    sandbox = FakeSandbox.CREATED[0]
    assert len(sandbox.kwargs["secrets"]) == 2  # ssh, optional Tailscale
    assert "volumes" not in sandbox.kwargs
    assert record["network"] == "none"


def test_spawn_honours_child_cap(fake_modal):
    for _ in range(boxes.MAX_CHILDREN):
        boxes.spawn("parent-1", {})
    with pytest.raises(ValueError, match="at most"):
        boxes.spawn("parent-1", {})


def test_list_filters_by_parent_and_reap_stops_children(fake_modal):
    boxes.spawn("parent-1", {})
    boxes.spawn("parent-2", {})
    assert len(boxes.list_children("parent-1")) == 1
    assert len(boxes.list_children("parent-2")) == 1
    stopped = boxes.reap("parent-1")
    assert len(stopped) == 1
    assert stopped[0]["status"] == "stopped"
    assert FakeSandbox.CREATED[0].terminated
    assert not FakeSandbox.CREATED[1].terminated


def test_stop_and_exec(fake_modal):
    record = boxes.spawn("parent-1", {})
    result = boxes.exec_command(record["id"], ["echo", "hi"])
    assert result["exit_code"] == 0
    stopped = boxes.stop(record["id"])
    assert stopped["status"] == "stopped"


def test_net_collects_sections(fake_modal):
    record = boxes.spawn("parent-1", {})
    details = boxes.net(record["id"])
    assert "eth0" in details["interfaces"]
    assert set(details) >= {"interfaces", "routes", "ports", "tun"}


@pytest.mark.parametrize(("kind", "name"), [
    ("toolbox", "devbox-ctf-toolbox"),
    ("standard", "devbox-ctf-standard"),
    ("forensics", "devbox-ctf-forensics"),
    ("rdp", "devbox-ctf-rdp"),
])
def test_image_for_uses_published_names(monkeypatch, kind, name):
    class FakeImage:
        @staticmethod
        def from_name(value):
            return value

    monkeypatch.setattr(boxes.modal, "Image", FakeImage)
    assert boxes._image_for(kind) == name
