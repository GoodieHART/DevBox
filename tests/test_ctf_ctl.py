"""Tests for the stdlib devbox-ctl client: parsing, env, requests and dry run."""

import io
import json
import urllib.error

import pytest

import runtime.ctf_ctl as ctl


def test_parser_defaults_are_the_locked_defaults():
    args = ctl.build_parser().parse_args(["spawn"])
    assert args.kind == "toolbox"
    assert args.profile == "small"
    assert args.network == "both"
    assert args.tailscale == "auto"
    assert args.volume is True


def test_spawn_options_map_overrides():
    args = ctl.build_parser().parse_args([
        "spawn", "--profile", "large", "--cpu", "2", "--memory", "4096",
        "--no-volume", "--package", "nmap", "--name", "Recon One",
    ])
    options = ctl.spawn_options(args)
    assert options["profile"] == "large"
    assert (options["cpu"], options["memory"]) == (2, 4096)
    assert options["volume"] is False
    assert options["packages"] == ["nmap"]
    assert options["name"] == "Recon One"


def test_load_env_prefers_process_environment(tmp_path, monkeypatch):
    env_path = tmp_path / "ctf.env"
    env_path.write_text(
        "CTF_CTL_URL=http://127.0.0.1:1234\nCTF_CTL_TOKEN=file\nCTF_PARENT_ID=p1\n"
    )
    monkeypatch.setenv("CTF_CTL_TOKEN", "process")
    values = ctl.load_env(str(env_path))
    assert values["CTF_CTL_TOKEN"] == "process"
    assert values["CTF_PARENT_ID"] == "p1"


def test_load_env_without_a_controller_exits(tmp_path):
    with pytest.raises(SystemExit, match="not running"):
        ctl.load_env(str(tmp_path / "missing"))


def test_request_sends_the_token_and_parses_json(monkeypatch):
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"ok": true}'

    def fake_urlopen(request, timeout=None):
        captured["request"] = request
        return Response()

    monkeypatch.setattr(ctl.urllib.request, "urlopen", fake_urlopen)
    result = ctl.request(
        "POST", "/spawn", {"kind": "toolbox"},
        env={"CTF_CTL_URL": "http://example", "CTF_CTL_TOKEN": "secret"},
    )
    assert result == {"ok": True}
    assert captured["request"].get_method() == "POST"
    assert captured["request"].headers["X-ctf-token"] == "secret"


def test_request_surfaces_the_controller_error(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise urllib.error.HTTPError(
            request.full_url, 400, "Bad Request", {},
            io.BytesIO(json.dumps({"error": {"message": "bad id"}}).encode()),
        )

    monkeypatch.setattr(ctl.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(SystemExit, match="bad id"):
        ctl.request("GET", "/info", env={"CTF_CTL_URL": "http://example",
                                         "CTF_CTL_TOKEN": "t"})


def test_dry_run_prints_options_without_contacting_the_controller(capsys, monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError("dry run must not contact the controller")

    monkeypatch.setattr(ctl, "request", unexpected)
    ctl.do_spawn({"kind": "toolbox", "profile": "small"}, dry_run=True)
    assert json.loads(capsys.readouterr().out)["profile"] == "small"


def test_spawn_confirmation_can_be_cancelled(capsys, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")
    ctl.do_spawn({"kind": "toolbox"}, env={})
    assert "Cancelled." in capsys.readouterr().out
