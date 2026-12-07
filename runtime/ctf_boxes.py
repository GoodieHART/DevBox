"""CTF child boxes: spawn, inspect and reap Modal Sandboxes from a parent box.

This module runs in the parent box's Python process, where Modal's ambient
identity is available. The in-box CLI talks to ``runtime.ctf_controller``
instead of calling Modal itself, so it also works inside a VM Sandbox.
"""

import os
import re
import time
import uuid

import modal

DICT_NAME = "devbox-ctf-children"
APP_NAME = "personal-devbox-launcher"
CHILD_TAG = "devbox-ctf-child"
PARENT_TAG = "devbox-ctf-parent"

DEFAULT_KIND = "toolbox"
DEFAULT_PROFILE = "small"
DEFAULT_NETWORK = "both"
DEFAULT_TIMEOUT_S = 1800
DEFAULT_IDLE_S = 900
MAX_CHILDREN = 4

PROFILES = {
    "small": {"cpu": 0.5, "memory": 1024, "gpu": None},
    "medium": {"cpu": 1.0, "memory": 2048, "gpu": None},
    "large": {"cpu": 2.0, "memory": 4096, "gpu": None},
    "gpu-t4": {"cpu": 1.5, "memory": 4096, "gpu": "t4"},
}
IMAGE_KINDS = {
    "toolbox": {"ports": [22], "ui": ""},
    "standard": {"ports": [22], "ui": ""},
    "forensics": {"ports": [22, 4096, 3389], "ui": "forensics"},
    "rdp": {"ports": [22, 3389], "ui": "rdp"},
}
GPU_CHOICES = {"t4", "l4", "a10g", "L40S"}
NETWORKS = {"none": (), "labs": ("labs",), "starting-point": ("starting-point",),
            "both": ("labs", "starting-point")}
PACKAGE_RE = re.compile(r"^[a-z0-9][a-z0-9+._-]*$")
TERMINAL = {"stopped", "error"}

_STATE = None


def set_state_for_testing(state):
    """Inject a Dict-like store so tests never touch a real Modal Dict."""
    global _STATE
    _STATE = state


def _state():
    return _STATE if _STATE is not None else modal.Dict.from_name(
        DICT_NAME, create_if_missing=True
    )


def _image_for(kind):
    # Published images instead of local-file image objects: Modal cannot
    # resolve add_local_* paths from inside the parent container.
    return modal.Image.from_name({
        "toolbox": "devbox-ctf-toolbox",
        "standard": "devbox-ctf-standard",
        "forensics": "devbox-ctf-forensics",
        "rdp": "devbox-ctf-rdp",
    }[kind])


def validate_packages(packages):
    """Validate apt specs before they reach a child's shell."""
    result = []
    for spec in packages or []:
        spec = str(spec).strip()
        if not PACKAGE_RE.fullmatch(spec):
            raise ValueError(f"invalid package name: {spec!r}")
        result.append(spec)
    from devbox_core.config import find_prohibited_packages

    denied = find_prohibited_packages(result)
    if denied:
        raise ValueError("refused package(s): " + ", ".join(sorted(set(denied))))
    return result


def resolve_config(options):
    """Turn raw CLI options into a checked, complete child configuration."""
    options = options or {}
    kind = options.get("kind") or DEFAULT_KIND
    if kind not in IMAGE_KINDS:
        raise ValueError(f"unknown image kind: {kind}")
    profile_name = options.get("profile") or DEFAULT_PROFILE
    if profile_name not in PROFILES:
        raise ValueError(f"unknown profile: {profile_name}")
    profile = PROFILES[profile_name]

    network = options.get("network") or DEFAULT_NETWORK
    if network not in NETWORKS:
        raise ValueError(f"unknown network: {network}")

    cpu = float(options.get("cpu") or profile["cpu"])
    memory = int(options.get("memory") or profile["memory"])
    gpu = options.get("gpu") or profile["gpu"]
    timeout = int(options.get("timeout") or DEFAULT_TIMEOUT_S)
    idle = int(options.get("idle") or DEFAULT_IDLE_S)
    if cpu < 0.125:
        raise ValueError("cpu must be at least 0.125")
    if memory < 128:
        raise ValueError("memory must be at least 128 MiB")
    if gpu and gpu not in GPU_CHOICES:
        raise ValueError(f"unknown GPU: {gpu}")
    if gpu and os.environ.get("DEVBOX_CPU_ONLY", "").strip().lower() in ("1", "true", "yes"):
        raise ValueError("GPU children are disabled by DEVBOX_CPU_ONLY")
    if not 60 <= timeout <= 86400:
        raise ValueError("timeout must be between 60 and 86400 seconds")
    if not 60 <= idle <= timeout:
        raise ValueError("idle must be between 60 seconds and the hard timeout")

    tailscale = options.get("tailscale", "auto")
    if tailscale is True:
        tailscale = "on"
    elif tailscale is False:
        tailscale = "off"
    if tailscale not in ("auto", "on", "off"):
        raise ValueError(f"unknown tailscale mode: {tailscale}")

    name = str(options.get("name") or "").strip().lower()
    name = re.sub(r"[^a-z0-9-]+", "-", name).strip("-")[:32]
    child_id = "ctf-" + uuid.uuid4().hex[:8]
    return {
        "kind": kind,
        "profile": profile_name,
        "network": network,
        "networks": list(NETWORKS[network]),
        "cpu": cpu,
        "memory": memory,
        "gpu": gpu,
        "timeout": timeout,
        "idle": idle,
        "tailscale": tailscale,
        "volume": bool(options.get("volume", True)),
        "packages": validate_packages(options.get("packages")),
        "name": name or child_id,
        "child_id": child_id,
        "ui": IMAGE_KINDS[kind]["ui"],
        "ports": IMAGE_KINDS[kind]["ports"],
    }


def _secret(name, key=None, required=True):
    """Resolve a Modal Secret, failing before a child is billed."""
    secret = modal.Secret.from_name(
        name, required_keys=[key]
    ) if key else modal.Secret.from_name(name)
    try:
        secret.hydrate()
    except Exception as error:  # noqa: BLE001 - a missing secret is a clear CLI error
        if not required:
            return None
        hint = f" {key}=\"...\"" if key else ""
        raise ValueError(
            f"Modal secret {name!r} is unavailable ({error}). Create it with: "
            f"modal secret create {name}{hint}"
        ) from error
    return secret


def _bootstrap(config):
    """Shell script run inside a fresh child to make it usable over SSH/RDP."""
    from devbox_core.config import HTB_VPN_NETWORKS

    arms = "\n".join(
        f'        {name}) connect_vpn {name} "${{{profile["key"]}:-}}" {profile["device"]} ;;'
        for name, profile in HTB_VPN_NETWORKS.items()
    )
    ui = ""
    if config["ui"] == "forensics":
        ui = (
            'mkdir -p /var/run/xrdp /run/dbus /root/.config/xfce4 /root/.cache/sessions\n'
            'opencode web --port 4096 --hostname 0.0.0.0 >/run/devbox/opencode.log 2>&1 &\n'
            'printf "#!/bin/sh\\nexec /usr/local/bin/startxfce4-wrapper\\n" > /root/.xsession\n'
            'chmod +x /root/.xsession\n'
        )
    if config["ui"]:
        ui += (
            'dbus-daemon --system --fork >/dev/null 2>&1 || true\n'
            'xrdp-sesman >/dev/null 2>&1 || true\n'
            'xrdp >/dev/null 2>&1 || true\n'
        )

    template = r'''#!/bin/sh
set -eu
mkdir -p /run/devbox /root/.ssh /var/run/sshd /data/ctf/__CHILD_ID__
if [ -n "${PUBKEYS:-}" ]; then printf '%s\n' "$PUBKEYS" > /root/.ssh/authorized_keys; fi
if [ -n "${PUBKEY:-}" ]; then printf '%s\n' "$PUBKEY" > /root/.ssh/authorized_keys; fi
chmod 600 /root/.ssh/authorized_keys

if [ -n "__PACKAGES__" ]; then
    apt-get update -qq && apt-get install -y __PACKAGES__
fi

connect_vpn() {
    label=$1 config=$2 device=$3
    [ -n "$config" ] || { printf '%s VPN pack is empty\n' "$label" >&2; return 1; }
    printf '%s' "$config" > "/run/devbox/htb-$label.ovpn"
    chmod 600 "/run/devbox/htb-$label.ovpn"
    openvpn --config "/run/devbox/htb-$label.ovpn" --dev "$device" \
        --pull-filter ignore "ifconfig-ipv6" --pull-filter ignore "route-ipv6" \
        --pull-filter ignore "redirect-gateway ipv6" \
        --log "/run/devbox/openvpn-$label.log" --daemon
    for _ in $(seq 1 60); do
        if grep -q 'Initialization Sequence Completed' "/run/devbox/openvpn-$label.log" 2>/dev/null; then
            printf '%s connected on %s\n' "$label" "$device"
            return 0
        fi
        sleep 1
    done
    printf '%s did not connect in 60s\n' "$label" >&2
    return 1
}

for network in __NETWORKS__; do
    case "$network" in
__ARMS__
        *) printf 'Unknown network: %s\n' "$network" >&2; exit 1 ;;
    esac
done

if [ -n "${TS_AUTHKEY:-}" ]; then
    PYTHONPATH=/root python3 -m runtime.tailscale_runtime up --hostname __NAME__ \
        >/run/devbox/tailscale.json 2>/run/devbox/tailscale.log || true
fi

/usr/sbin/sshd
sh /usr/local/bin/devbox-tmux devbox 3 || true
__UI__
printf 'ready\n' > /run/devbox/ctf-ready
'''
    return (template
            .replace("__CHILD_ID__", config["child_id"])
            .replace("__PACKAGES__", " ".join(config["packages"]))
            .replace("__NETWORKS__", " ".join(config["networks"]))
            .replace("__ARMS__", arms)
            .replace("__NAME__", config["name"])
            .replace("__UI__", ui))


def _connections(sandbox, ports):
    """Connection strings from the published Sandbox tunnels."""
    try:
        tunnels = sandbox.tunnels(timeout=120)
    except Exception:  # noqa: BLE001 - tunnels are optional info, not a launch failure
        tunnels = {}
    result = {}
    if 22 in tunnels:
        tunnel = tunnels[22]
        result["ssh"] = (
            f"ssh root@{tunnel.unencrypted_host} -p {tunnel.unencrypted_port} "
            '-t "tmux attach -t devbox"'
        )
    if 4096 in ports and 4096 in tunnels:
        tunnel = tunnels[4096]
        result["web"] = f"http://{tunnel.unencrypted_host}:{tunnel.unencrypted_port}"
    if 3389 in ports and 3389 in tunnels:
        tunnel = tunnels[3389]
        result["rdp"] = f"{tunnel.unencrypted_host}:{tunnel.unencrypted_port} (root/devbox123)"
    return result


def spawn(parent_id, options):
    """Create a child Sandbox and publish its record. Returns the record."""
    config = resolve_config(options)
    state = _state()
    active = [record for key in state.keys()
              if (record := state.get(key)) and record.get("parent_id") == parent_id]
    if len(active) >= MAX_CHILDREN:
        raise ValueError(f"at most {MAX_CHILDREN} active children per parent; stop one first")

    secrets = [_secret("ssh-public-key")]
    nets = config["networks"]
    if "labs" in nets:
        secrets.append(_secret("htb-vpn", "HTB_OVPN_CONFIG"))
    if "starting-point" in nets:
        secrets.append(_secret("htb-starting-point", "HTB_SP_OVPN_CONFIG"))
    if config["tailscale"] != "off":
        ts = _secret("tailscale-devbox-auth", "TS_AUTHKEY",
                     required=config["tailscale"] == "on")
        if ts is not None:
            secrets.append(ts)

    volume = None
    if config["volume"]:
        volume = modal.Volume.from_name("my-dev-volume", create_if_missing=True)
    kwargs = {
        "app": modal.App.lookup(APP_NAME, create_if_missing=True),
        "image": _image_for(config["kind"]),
        "runtime": "vm",
        "secrets": secrets,
        "env": {"DEVBOX_NAME": config["name"]},
        "unencrypted_ports": config["ports"],
        "timeout": config["timeout"],
        "idle_timeout": config["idle"],
        "cpu": config["cpu"],
        "memory": config["memory"],
    }
    if config["gpu"]:
        kwargs["gpu"] = config["gpu"]
    if volume is not None:
        kwargs["volumes"] = {"/data": volume}
    sandbox = modal.Sandbox.create("sleep", "infinity", **kwargs)

    record = {
        "id": config["child_id"],
        "parent_id": parent_id,
        "name": config["name"],
        "kind": config["kind"],
        "profile": config["profile"],
        "status": "starting",
        "sandbox_id": sandbox.object_id,
        "created_at": time.time(),
        "cpu": config["cpu"],
        "memory": config["memory"],
        "gpu": config["gpu"],
        "timeout": config["timeout"],
        "idle": config["idle"],
        "network": config["network"],
        "tailscale": config["tailscale"],
        "packages": config["packages"],
        "volume": config["volume"],
        "connections": {},
        "error": "",
    }
    state.put(record["id"], record)
    try:
        sandbox.filesystem.write_text(_bootstrap(config), "/run/ctf-child.sh")
        process = sandbox.exec("sh", "/run/ctf-child.sh")
        error = process.stderr.read()
        if error:
            record["error"] = error[-500:]
        record["connections"] = _connections(sandbox, config["ports"])
        record["status"] = "running"
        try:
            sandbox.set_tags({CHILD_TAG: "true", PARENT_TAG: parent_id,
                              "ctf-kind": config["kind"], "ctf-name": config["name"]})
        except Exception:  # noqa: BLE001 - tags are only a discovery convenience
            pass
    except Exception as error:  # noqa: BLE001 - surface the failure in the record
        record["status"] = "error"
        record["error"] = str(error)[:500]
        try:
            sandbox.terminate(wait=True)
        except Exception:  # noqa: BLE001
            pass
    state.put(record["id"], record)
    return record


def list_children(parent_id):
    """Return this parent's child records, newest first."""
    state = _state()
    records = [record for key in state.keys()
               if (record := state.get(key)) and record.get("parent_id") == parent_id]
    return sorted(records, key=lambda item: item.get("created_at", 0), reverse=True)


def _find(child_id):
    record = _state().get(child_id)
    if record is None:
        raise ValueError(f"unknown child: {child_id}")
    return record


def info(child_id):
    """Return a child record, refreshing live tunnel and process status."""
    record = _find(child_id)
    try:
        sandbox = modal.Sandbox.from_id(record["sandbox_id"])
        if record["status"] not in TERMINAL:
            code = sandbox.poll()
            if code is not None:
                record["status"] = "stopped"
            record["connections"] = _connections(
                sandbox, [22, 4096, 3389] if record["kind"] == "forensics"
                else [22, 3389] if record["kind"] == "rdp" else [22]
            )
            try:
                tailscale = sandbox.filesystem.read_text("/run/devbox/tailscale.json")
                record["tailscale_info"] = tailscale.strip()[:1000]
            except Exception:  # noqa: BLE001 - no Tailscale is normal
                pass
        _state().put(child_id, record)
    except Exception as error:  # noqa: BLE001 - stale records stay readable
        record["error"] = str(error)[:500]
    return record


def net(child_id):
    """Collect live network details from a child with one exec."""
    record = _find(child_id)
    sandbox = modal.Sandbox.from_id(record["sandbox_id"])
    command = (
        "printf '==interfaces==\\n'; ip -br addr 2>&1; "
        "printf '==routes==\\n'; ip route 2>&1; "
        "printf '==links==\\n'; ip -br link 2>&1; "
        "printf '==ports==\\n'; ss -lntup 2>&1; "
        "printf '==tun==\\n'; ls -l /dev/net/tun 2>&1; "
        "printf '==vpn==\\n'; pgrep -a openvpn 2>&1 || true; "
        "printf '==tailscale==\\n'; cat /run/devbox/tailscale.json 2>&1 || true"
    )
    process = sandbox.exec("sh", "-c", command, timeout=30)
    output = process.stdout.read()
    sections = {}
    current = None
    for line in output.splitlines():
        if line.startswith("==") and line.endswith("=="):
            current = line[2:-2]
            sections[current] = []
        elif current is not None:
            sections[current].append(line)
    return {key: "\n".join(lines).strip() for key, lines in sections.items()}


def exec_command(child_id, argv):
    """Run one command in a child and return its output."""
    record = _find(child_id)
    if not argv:
        raise ValueError("command is required")
    sandbox = modal.Sandbox.from_id(record["sandbox_id"])
    process = sandbox.exec(*argv, timeout=120)
    stdout = process.stdout.read()
    stderr = process.stderr.read()
    return {"exit_code": process.wait(), "stdout": stdout, "stderr": stderr}


def stop(child_id):
    """Terminate a child and mark its record stopped."""
    record = _find(child_id)
    if record["status"] not in TERMINAL:
        try:
            modal.Sandbox.from_id(record["sandbox_id"]).terminate(wait=True)
        except Exception as error:  # noqa: BLE001 - already gone is fine
            record["error"] = str(error)[:500]
        record["status"] = "stopped"
        _state().put(child_id, record)
    return record


def reap(parent_id):
    """Terminate every non-terminal child of a parent (best effort)."""
    result = []
    for record in list_children(parent_id):
        if record["status"] in TERMINAL:
            continue
        try:
            modal.Sandbox.from_id(record["sandbox_id"]).terminate(wait=True)
            record["status"] = "stopped"
        except Exception as error:  # noqa: BLE001 - cleanup must not mask a shutdown
            record["status"] = "error"
            record["error"] = str(error)[:500]
        _state().put(record["id"], record)
        result.append(record)
    return result
