# DevBox — agent notes

Modal-based on-demand DevBox launcher. Entrypoints stay at the repo root so Modal commands don't change.

## Commands that matter

- `modal run devbox.py` — interactive launcher (local entrypoint `main`). 7 choices: 1 Standard, 2 AI Coding, 3 LLM Playroom, 4 RDP Desktop, 5 llama.cpp CPU, 6 Forensics, 7 llama.cpp GPU. Standard/Forensics also offer HTB VM variants.
- `modal run -d devbox.py` — detached, survives local network drops. Teardown is `modal app stop --yes <app-id>`; a `RemoteError: Runner terminated` in the detached client afterwards is expected.
- `modal run devbox.py::cost_report` — rollup of `/data/.cost/sessions/`; add `--reconcile` to check against Modal's billing API.
- `modal deploy hermes_app.py` — separate app (`hermes-gateway`, own URL/schedule); needs `hermes-env` and `telegram-bot-secret`.
- Without a GPU payment method: `DEVBOX_CPU_ONLY=1 modal run devbox.py`. GPU functions are *not registered at all* under this flag (`_unless_cpu_only` in `devbox.py`), so Modal skips GPU validation. On PowerShell: `$env:DEVBOX_CPU_ONLY = "1"; modal run devbox.py`.
- `RDP_QUALITY=low|balanced|high`, `RDP_MAX_BPP=16`, `DEVBOX_RDP_FORCE_RESOLUTION=0` override the interactive RDP prompt.

## Verification

- `python -m pytest tests -q` — full suite (~400 tests, ~10 s), no Modal credentials needed.
- Tests are mostly AST/source-analysis, not imports: importing `devbox.py` performs Volume/Secret lookups at module scope. Follow that style for new structural tests.
- No `pyproject.toml`, `pytest.ini`, or `requirements-dev.txt`. `modal` is a local user prerequisite; pytest is assumed installed.

## Packaging — breaks remote containers, passes local tests

- Any new first-party module imported at module scope by `devbox.py`/`runtime`/`ui`/`integrations` must be added to **every relevant** `add_local_python_source(...)` in `devbox_core/images.py`, with `copy=True`. Functions get serve mounts, but VM Sandboxes get nothing, so missing modules crash-loop with `ModuleNotFoundError` at container import. `tests/test_image_packaging.py` and `tests/test_opencode.py` cover this.
- Files needed inside a VM Sandbox (`integrations/tmux.conf`, `integrations/zshrc`, `ui/quotes.json`) use `add_local_file(..., copy=True)` before `.add_local_python_source(...)`; tests assert that order.
- Write files in `.run_commands()` with `printf '%s\n' ...` — Modal parses these as Dockerfile lines, so heredoc bodies are not reliably valid.
- The `DEVBOX_CPU_ONLY` gate is intentionally inline in `devbox.py` (zero packaging), not in `devbox_core/`.

## Secrets

- Required: `ssh-public-key` (`PUBKEY`, or `PUBKEYS` with one key per line).
- Optional: `gemini-api-key`, `exa-api-key`, `opencode-server-password` (`OPENCODE_SERVER_PASSWORD`), `tailscale-devbox-auth` (`TS_AUTHKEY`), `hermes-env`, `telegram-bot-secret`.
- HTB VMs need `htb-vpn`/`HTB_OVPN_CONFIG` and/or `htb-starting-point`/`HTB_SP_OVPN_CONFIG`; missing keys fail before a sandbox is billed, printing the `modal secret create` command. Tailscale is optional (falls back to the Modal tunnel).

## Runtime invariants

- Only `/data` persists; `/root` resets each launch. Dotfile persistence is symlink-based (`runtime/persistence_utils.py`).
- OpenCode config: the AI Coding box bakes `integrations/opencode-coding.json` (no REA MCP); Forensics bakes `integrations/opencode.json` (REA MCP). `seed_opencode_config()` only writes `/root/.config/opencode/opencode.json` if absent/empty, so editing a baked config won't affect an existing volume.
- Idle: standard 5 min; OpenCode/Forensics 30 min based on established port-4096 connections via `ss` (`count_web_clients()`), not HTTP status; llama.cpp 1 h.
- `~/Desktop` is symlinked onto the persisted volume, hiding image-baked entries; `install_desktop_shortcuts()` runs after `setup_persistence()` to re-copy them. Persisted `/root/.bashrc` can shadow image wrappers (runtime strips `/opt/jadx/bin`).
- `devbox_core/config.py` denylists mining and credential-cracking packages, enforced at image build and again before installing extra launch-time packages; a refused package aborts the launch.
- CTF child boxes: `devbox-ctl spawn|list|info|net|exec|stop|menu` is baked into both Forensics parents as a standalone script. The controller (`runtime/ctf_controller.py`) lives in the parent Function; the CLI (`runtime/ctf_ctl.py`) is stdlib-only and reads `/run/devbox/ctf.env`. Never define a module-level `list` in `runtime/ctf_boxes.py` — it shadows the builtin used by `resolve_config`.
- Child boxes use published Modal images (`devbox-ctf-<kind>`), not local-file image objects: Modal cannot resolve `add_local_*` paths from inside a running Function. Republish after editing `devbox_core/images.py`, or spawns reuse the old published image.

## Stale or dead sources

- `runtime/gpu_utils.py` is unreferenced and broken (`BASE_GPU_ARGS["secrets"]` is a string of Python source). `GPU_DEVBOX_ARGS` is effectively dead: `build_devbox_args` passes `is_rdp=True`. Live GPU config spans `config.py`, `devbox.py`, `ui/launcher_menu.py`, and `runtime/shared_runtime.py`.
- README's "Launcher Options" lists 6 boxes; the launcher has 7 (llama.cpp CPU and GPU are separate). Its architecture table also omits newer modules — search the code.
- Planning and handoff notes can describe unshipped work. Check that the corresponding modules exist before treating a feature as implemented.

## Modal API

`MODAL_KNOWLEDGE.md` holds the full Modal API reference — read it when you need exact syntax, deprecations, or GPU/volume/secret details. Modal changes fast: confirm unfamiliar APIs against `modal.com/llms-full.txt` and avoid deprecated forms. Keep app/resource names kebab-case.
