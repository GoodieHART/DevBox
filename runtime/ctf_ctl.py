"""In-box CLI and menu for CTF child boxes.

Stdlib only: it talks to the controller over HTTP, so it runs both in a
Function box and inside an HTB VM Sandbox without Modal credentials.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ENV_PATH = "/run/devbox/ctf.env"


def load_env(path=ENV_PATH):
    """Read the controller URL/token written at box startup."""
    values = {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
    except OSError:
        pass
    values["CTF_CTL_URL"] = os.environ.get("CTF_CTL_URL", values.get("CTF_CTL_URL", ""))
    values["CTF_CTL_TOKEN"] = os.environ.get("CTF_CTL_TOKEN", values.get("CTF_CTL_TOKEN", ""))
    values["CTF_PARENT_ID"] = os.environ.get("CTF_PARENT_ID", values.get("CTF_PARENT_ID", ""))
    if not values["CTF_CTL_URL"]:
        raise SystemExit("CTF controller is not running in this box")
    return values


def request(method, path, body=None, *, env=None):
    """Send one authenticated JSON request to the controller."""
    env = env or load_env()
    data = json.dumps(body or {}).encode() if body is not None else None
    req = urllib.request.Request(
        env["CTF_CTL_URL"].rstrip("/") + path,
        data=data,
        method=method,
        headers={"X-CTF-Token": env["CTF_CTL_TOKEN"],
                 "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        try:
            payload = json.loads(error.read().decode())
            message = payload.get("error", {}).get("message", error.reason)
        except Exception:  # noqa: BLE001 - a proxy error body is not JSON
            message = str(error.reason)
        raise SystemExit(f"controller error ({error.code}): {message}")
    except urllib.error.URLError as error:
        raise SystemExit(f"cannot reach controller: {error.reason}")


def _emit(value, as_json):
    if as_json:
        print(json.dumps(value, indent=2))
    else:
        print(value)


def _box_lines(record):
    lines = [
        f"  id:       {record.get('id')}",
        f"  name:     {record.get('name')}",
        f"  image:    {record.get('kind')} ({record.get('profile')})",
        f"  status:   {record.get('status')}",
        f"  resources:{record.get('cpu')} CPU / {record.get('memory')} MiB"
        + (f" / {record.get('gpu')}" if record.get("gpu") else ""),
        f"  network:  {record.get('network')}  tailscale={record.get('tailscale')}",
        f"  timeouts: hard={record.get('timeout')}s idle={record.get('idle')}s",
    ]
    for name, value in (record.get("connections") or {}).items():
        lines.append(f"  {name:<9} {value}")
    if record.get("error"):
        lines.append(f"  error:    {record['error']}")
    return "\n".join(lines)


def spawn_options(args):
    """CLI arguments to the option dict accepted by the controller."""
    options = {
        "kind": args.kind,
        "profile": args.profile,
        "network": args.network,
        "tailscale": args.tailscale,
        "volume": args.volume,
        "packages": args.package,
    }
    for key in ("name", "cpu", "memory", "gpu", "timeout", "idle"):
        value = getattr(args, key, None)
        if value is not None:
            options[key] = value
    return options


def do_spawn(options, *, as_json=False, yes=False, dry_run=False, env=None):
    if dry_run:
        print(json.dumps(options, indent=2, sort_keys=True))
        return
    if not as_json and not yes:
        print("About to allocate a child box:")
        for key, value in sorted(options.items()):
            print(f"  {key}: {value}")
        try:
            answer = input("Proceed? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return
    payload = request("POST", "/spawn", options, env=env)["box"]
    _emit(_box_lines(payload) if not as_json else payload, as_json)


def cmd_spawn(args):
    do_spawn(spawn_options(args), as_json=args.json, yes=args.yes, dry_run=args.dry_run)


def cmd_list(args):
    boxes = request("GET", "/list")["boxes"]
    if args.json:
        print(json.dumps(boxes, indent=2))
        return
    if not boxes:
        print("No child boxes.")
        return
    print(f"{'ID':<18} {'NAME':<20} {'IMAGE':<12} {'STATUS':<10} {'AGE':>7}")
    now = __import__("time").time()
    for box in boxes:
        age = int(now - box.get("created_at", now))
        print(f"{box.get('id', ''):<18} {box.get('name', ''):<20} "
              f"{box.get('kind', ''):<12} {box.get('status', ''):<10} {age:>6}s")


def cmd_info(args):
    box = request("GET", "/info?" + urllib.parse.urlencode({"id": args.id}))["box"]
    _emit(_box_lines(box) if not args.json else box, args.json)


def cmd_net(args):
    details = request("GET", "/net?" + urllib.parse.urlencode({"id": args.id}))["net"]
    if args.json:
        print(json.dumps(details, indent=2))
        return
    for name, value in details.items():
        print(f"\n== {name} ==\n{value}")


def cmd_stop(args):
    box = request("POST", "/stop", {"id": args.id})["box"]
    print(f"Stopped {box['id']} ({box['status']})")


def cmd_exec(args):
    result = request("POST", "/exec", {"id": args.id, "argv": args.command})["result"]
    if result.get("stdout"):
        print(result["stdout"], end="")
    if result.get("stderr"):
        print(result["stderr"], end="", file=sys.stderr)
    return int(result.get("exit_code") or 0)


def cmd_health(args):
    _emit(request("GET", "/health"), args.json)


def cmd_menu(args):
    """Prompt-driven wrapper around spawn."""
    def ask(label, default):
        value = input(f"{label} [{default}]: ").strip()
        return value or default

    print("CTF child box")
    kind = ask("image (toolbox/standard/forensics/rdp)", "toolbox")
    profile = ask("profile (small/medium/large/gpu-t4)", "small")
    network = ask("network (none/labs/starting-point/both)", "both")
    name = ask("name (blank = generated)", "")
    tailscale = ask("tailscale (auto/on/off)", "auto")
    packages = ask("extra apt packages (space separated)", "")
    options = {
        "kind": kind, "profile": profile, "network": network,
        "tailscale": tailscale, "volume": True,
        "packages": packages.split(),
    }
    if name:
        options["name"] = name
    do_spawn(options)


def build_parser():
    parser = argparse.ArgumentParser(prog="devbox-ctl", description="Manage CTF child boxes")
    sub = parser.add_subparsers(dest="command", required=True)

    spawn = sub.add_parser("spawn", help="allocate a child box")
    spawn.add_argument("--kind", default="toolbox",
                       choices=["toolbox", "standard", "forensics", "rdp"])
    spawn.add_argument("--profile", default="small",
                       choices=["small", "medium", "large", "gpu-t4"])
    spawn.add_argument("--network", default="both",
                       choices=["none", "labs", "starting-point", "both"])
    spawn.add_argument("--tailscale", default="auto", choices=["auto", "on", "off"])
    spawn.add_argument("--name", default=None)
    spawn.add_argument("--package", action="append", default=[])
    spawn.add_argument("--cpu", type=float, default=None)
    spawn.add_argument("--memory", type=int, default=None)
    spawn.add_argument("--gpu", default=None)
    spawn.add_argument("--timeout", type=int, default=None)
    spawn.add_argument("--idle", type=int, default=None)
    spawn.add_argument("--no-volume", dest="volume", action="store_false", default=True)
    spawn.add_argument("--yes", action="store_true")
    spawn.add_argument("--dry-run", action="store_true")
    spawn.add_argument("--json", action="store_true")
    spawn.set_defaults(func=cmd_spawn)

    listing = sub.add_parser("list", help="list this parent's children")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=cmd_list)

    info = sub.add_parser("info", help="show one child")
    info.add_argument("id")
    info.add_argument("--json", action="store_true")
    info.set_defaults(func=cmd_info)

    net = sub.add_parser("net", help="show a child's network details")
    net.add_argument("id")
    net.add_argument("--json", action="store_true")
    net.set_defaults(func=cmd_net)

    stop = sub.add_parser("stop", help="terminate a child")
    stop.add_argument("id")
    stop.set_defaults(func=cmd_stop)

    execute = sub.add_parser("exec", help="run a command in a child")
    execute.add_argument("id")
    execute.add_argument("command", nargs=argparse.REMAINDER)
    execute.set_defaults(func=cmd_exec)

    health = sub.add_parser("health", help="check the controller")
    health.add_argument("--json", action="store_true")
    health.set_defaults(func=cmd_health)

    menu = sub.add_parser("menu", help="interactive spawn wizard")
    menu.set_defaults(func=cmd_menu)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main() or 0)
