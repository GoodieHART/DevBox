# Modal Personal DevBox Launcher

## Table of Contents

- [Backstory](#backstory)
- [Quick Start](#quick-start)
- [Overview](#overview)
- [Features](#features)
- [Launcher Options](#launcher-options)
- [GPU Options](#gpu-options)
- [Prerequisites](#prerequisites)
- [Setup](#setup)
- [Connecting](#connecting)
- [Important Notes](#important-notes)
- [Troubleshooting](#troubleshooting)
- [Architecture](#architecture)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [Thanks & Inspirations](#thanks--inspirations)

## Backstory

Most of us aren't privileged enough to buy those high end PCs or pay for cloud VPS subscriptions from AWS, GCP, and the rest. We mostly stick to their free tiers which, let's be real, are super limited. But either way, we are forever grateful for the generosity from these companies 🙏.

### The AI Exploration Rabbit Hole

About a while back last year, I was actively exploring the AI landscape. And when I say explore, I mean *explore* — I was freaking looking into a lot of new technologies as they came to the space. New models, new prompting techniques, image and video generation, embeddings — I mean virtually everything! Heck, at one point I had wanted to train my own AI model 😅, but I told myself calm down, you no fit sabi everything (although, not totally crossed off my checklist yet 😉).

But anyone who's been in the AI space already knows you can't run AI models on potato hardware. Even at that, you can't get decent results from some models under 4B parameters, and from 4B above you're looking at purchasing expensive GPUs to get something going. Ayoo! Doesn't mean I didn't try running some models on my potato PC 😂, but damn was it slow. I'll leave this at that.

### My Hardware Reality

```
u0_a191 @localhost
-----------------
OS: Android 7.1.1 armv7l
Host: samsung SM-G600S
Kernel: 3.10.49-13209801
CPU: Qualcomm MSM8916 (4) @ 998MHz
Memory: 1484MiB / 1889MiB
```

Yeah not exactly a powerhouse this phone. Most stuff I did on it was through Termux and trying to do any kind of serious work on it was a constant struggle. The thing would get hot enough to be uncomfortable, lag at the worst possible moments 😭, and just couldn't handle the tools I wanted to experiment with. It was frustrating but I loved the little guy either ways 😆

```
Potato PC
---------
CPU: Intel Celeron N3150 @ 2.08GHz (max)
RAM: 8GB
```

I did also have a laptop with entry level specs but bandwidth data where I'm from is a huge problem and really expensive. Downloading large packages was a straight up NO GO zone!

### The VPS Search

At about the same time, I was also scanning the VPS landscape, constantly looking for an affordable but quality solution for my use case. Although the search didn't quite come out successfully because of my budget at the time.

### The Rabbit Hole Journey

I am one of those guys who has watched nearly every YouTube video promising "free VPS servers". Man that was a wild and fun rabbit hole. It exposed me to a ton of scripts clever workarounds, which ultimately shaped my knowledge in networking and Linux as a whole. Still got a long way to go sha, but it was a good run.

### Discovering Modal and the Spark

But as time moved on, I casually stumbled across this platform — Modal. Look man, I think this has got to be one of the most insane coincidences ever. *The AI Platform For Developers* was the first message I was greeted with on their website. Then I started looking around, read their docs, looked at their example codes, and went through their guide on how to get started.

I was experimenting, trying out their examples, noting down key points, ran some AI models I always wanted to try out, saw that their systems use Linux underneath the hood, saw in the docs the ability to expose ports as tunnels, saw storage functionality, and the mindmap just kept expanding — linking pieces together, running some awesome stuff from their docs. And boom, an idea emerged 💡.

### My Conviction and Closing Note

One thing has always been crystal clear to me though, true innovation comes from the most trying and difficult times in a person's life. You look at every available option and alternative, dig deeper than anyone else into a specific problem, and just when everything feels pointless BAM! you hit a breakthrough. One that doesn't just solve your problem but ends up helping others too.

My brothers and sisters the world is EVIL. But do not conform to the pattern of this world. Love one another, help others in need and be the reason someone smiles today 😊

Which brings me, ladies and gentlemen, to the main focus of my creation log and overview — DevBox.

I hope you enjoy using DevBox as much as I am!

## ⚠️ Warnings & Open Letter

I plead with all users of this project to refrain from any illegal activities on the Modal platform. This includes but is not limited to:

- **Cryptocurrency mining** — Do not use DevBox for mining any cryptocurrency
- **DDoS attacks** — Do not use this project to launch distributed denial-of-service attacks
- **Hosting illegal content** — Do not store or distribute illegal material
- **Spam & botnets** — Do not run spam operations or botnet infrastructure
- **Password cracking** — DevBox ships no credential-cracking tools, and installing them is refused
- **Any activity that violates Modal's Terms of Service**

This is not just a request, it is enforced in code. `devbox_core/config.py` keeps a denylist — `MINING_PACKAGES_DENYLIST` and `CREDENTIAL_CRACKING_PACKAGES_DENYLIST` — that is checked every time an image is built and again before any `apt-get install` runs for the extra packages you pass at launch. A refused package aborts the launch before anything is installed.

And know what happens if you find a way around it anyway. [Modal's Terms of Service](https://modal.com/legal/terms) (§1.5) name cryptocurrency mining as a Prohibited Purpose, and Modal's runtime analyses the programs running inside your container to catch exactly this. When it matches, the container is killed and the workspace is banned — Modal wrote about how that detection works in their own [engineering post](https://modal.com/blog/catching-cryptominers). The ban lands on the workspace running DevBox, not only on the person who triggered it, so one bad launch can take the whole project down for everyone else.

It's common for people to try and abuse free or generous cloud platforms, which ultimately hurts legitimate experimenters, researchers, and developers who are just trying to learn, build, and create awesome stuff. Don't be that person.

---

**An open letter to the team at Modal:**

I plead with you to ban only the accounts of people who actively abuse your platform, and leave legitimate users be. The vast majority of us are here to experiment, learn, and build real things. Please don't let the actions of a few bad actors restrict the many who use your platform responsibly.

---

Thank you all for your understanding. Enjoy DevBox!

## Quick Start

Already got Python and a Modal account? You're 3 commands away from your first DevBox.

**Step 1:** Install the Modal CLI:

```bash
pip install modal
modal setup
```

**Step 2:** Set up your SSH key (DevBox needs this to let you in):

```bash
modal secret create ssh-public-key PUBKEY="$(cat ~/.ssh/id_rsa.pub)"
```

**Step 3:** Launch it:

```bash
modal run devbox.py
```

After a bit (first run takes 30-45 mins to build the image), you'll see something like this:

```
🚀 Your DevBox is ready!
Paste this command into your terminal:
ssh root@<host> -p <port> -t "tmux attach -t devbox"
```

Paste that SSH command into a new terminal and you're in. That's it.

> **Heads up:** Only the `/data` directory is persistent. Save your work there. Everything else resets on each launch.

For the full setup guide (all 3 secrets, GPU options, RDP, WebUI), check the sections below.
## Overview

This repository contains a Modal script (`devbox.py`) for launching a secure, personal, and on-demand remote development environment (DevBox). It provides a flexible and cost-effective way to get a powerful, cloud-based development environment with persistent storage, accessible via SSH.

The script launches a general-purpose DevBox, a Debian environment with essential development tools, and allows for the dynamic installation of extra packages at launch time.

## Features

-   **Standard DevBox**: A general-purpose Debian environment with essential development tools (`git`, `vim`, `curl`, `build-essential`, etc.). Supports optional GPU acceleration (T4, L4, A10G, L40S). Allows dynamic installation of extra `apt` packages at launch time.
-   **zsh Shell**: zsh is the login shell, with autosuggestions, syntax highlighting, `zsh-completions`, and the Starship prompt. The setup lives in `/etc/devbox/zshrc`, so tmux panes, RDP terminals, and the HTB VM all get it.
-   **Persistent Storage**: Uses a `modal.Volume` to provide a persistent `/data` directory, ensuring your work is saved between sessions.
-   **Secure SSH Access**: Automatically injects your public SSH key for secure, passwordless access.
-   **Auto-Shutdown**: Includes an idle timer that automatically shuts down the container after 5 minutes of inactivity to save costs.
-   **Resource Allocation**: The environment is configured with appropriate CPU and memory resources for its intended task.
-   **Interactive Launcher**: A simple command-line prompt to choose from 6 specialized DevBox configurations.
-   **CTF Child Boxes**: Forensics boxes can allocate sibling boxes from an SSH shell with `devbox-ctl`, each with its own resources, network and `/data` subdirectory.

## Launcher Options

When you run `modal run devbox.py`, you'll be presented with the DevBox configurations below. Here's what each one does:

### 1. 🛠️ Standard DevBox

A general-purpose Debian environment with essential dev tools — `git`, `nano`, `neovim`, `curl`, `build-essential`, `clang`, `cmake`, `htop`, and more. You can optionally attach a GPU (T4, L4, A10G, or L40S) at launch. Install extra `apt` packages on the fly.

**Best for:** Everyday coding, scripting, compiling, general Linux work.

**Resources:** 0.5 vCPU / 1GB RAM (CPU) · 1.0 vCPU / 2GB RAM (GPU)

---

### 2. 🤖 AI Coding Box

Pre-installed with **OpenCode** and **Gemini CLI** for AI-assisted coding sessions right out of the box. OpenCode sessions persist under `/data/projects`; the box does not include REA or reverse-engineering tools.

**Best for:** AI-powered pair programming, code review, and development assistance.

**Resources:** 0.5 vCPU / 1GB RAM

---

### 3. 🧪 LLM Playroom

Comes with **Ollama** pre-installed. Pull and run any open-source model with a single command — no local hardware needed.

**Best for:** Running and testing open-source language models, AI experimentation.

**Resources:** 1.0 vCPU / 2GB RAM

---

### 4. 🖥️ RDP Desktop Box

A full **XFCE graphical desktop** accessible via RDP. Comes with `xrdp`, `xfce4`, and a suite of desktop goodies. Username is `root`, password is `devbox123`. Optional GPU acceleration available. The launcher also asks for a [quality profile](#rdp-quality-profiles), so a slow client connection still gets a usable desktop.

**Best for:** When you need a full desktop environment — GUI apps, browsers, visual workflows.

**Resources:** 1.0 vCPU / 2GB RAM (CPU) · 1.5 vCPU / 4GB RAM (GPU)

---

### 5. 🔬 llama.cpp Research Center

The most feature-rich box. Comes with a curated catalog of **7 pre-configured GGUF models** plus the ability to load any custom HuggingFace GGUF. Each model has individually tuned temperature, top_p, and top_k settings. Includes a built-in **WebUI** (SvelteKit-based chat interface on port 8080) and **EXA Search integration** for function-calling web search.

**Models available:**
- Qwen3.5-9B (General reasoning, 256K context)
- Dolphin3.0-3B (Fast, abliterated)
- DeepSeek-R1-7B-Uncensored (Math/science specialist)
- Qwen2.5-Coder-7B (Coding specialist)
- SmolVLM-500M (Image captioning)
- Gemma3-4B (Multimodal)
- Custom (Any HuggingFace GGUF URL)

**Note:** Model selection happens *after* you connect via SSH — you'll be prompted interactively.

**Resources:** 2.0 vCPU / 8GB RAM · 1 hour idle timeout

---

### 6. 🔍 Forensics & Reverse Engineering Box

Comes with **Volatility3**, symbol files for Windows/Linux/macOS, OpenCode web + SSH, REA MCP, Ghidra, JADX, Apktool, GDB, Binwalk, Tshark, WABT, WPScan, Firefox, and the Java/native analysis stack, plus a full **XFCE desktop over RDP** for graphical work. Forensic projects persist under `/data/forensics`, with analysis uploads under `/data/forensics/uploads`.

**Best for:** CTF challenges, incident response, malware analysis, digital forensics investigations.

**Resources:** 2.0 vCPU / 8GB RAM

---

### OpenCode access

The AI Coding Box and Forensics & Reverse Engineering Box both run `opencode web --port 4096 --hostname 0.0.0.0` with SSH access. Coding sessions use `/data/projects`; forensic sessions use `/data/forensics`. Attach from SSH with `opencode attach <printed OpenCode web URL>`.

The Forensics box is the only box that includes REA and native reverse-engineering tooling. The optional `opencode-server-password` Modal Secret enables password authentication for both OpenCode-enabled boxes; otherwise the private tunnel URL is the access credential.

### CTF child boxes

The Forensics Function box and the Forensics HTB VM can allocate child boxes from inside the box — useful for isolating a second target or running a scan without touching the parent. Use `devbox-ctl` from an SSH shell or tmux pane:

```sh
devbox-ctl spawn --profile small --network both --name recon-one
devbox-ctl list --json
devbox-ctl info <child-id>
devbox-ctl net <child-id>
devbox-ctl exec <child-id> ip -br addr
devbox-ctl stop <child-id>
devbox-ctl menu
```

The controller runs in the parent Function, where Modal's ambient identity lives; the CLI is stdlib-only and reads its URL and token from `/run/devbox/ctf.env`. Children are VM Sandboxes: default `small` (0.5 CPU / 1 GiB), a 30-minute hard and 15-minute idle timeout, both HTB networks, Tailscale when `tailscale-devbox-auth` exists, and shared `/data` under `/data/ctf/<child-id>`. At most four children per parent, and they are terminated when the parent exits. Use `--dry-run` to preview the allocation, `--yes` to skip confirmation, `--no-volume` to omit `/data`, and `--cpu/--memory/--gpu/--timeout/--idle` to override resources before allocation.

`devbox-ctl` is baked as a standalone Python script at `/usr/local/bin/devbox-ctl`, so it needs no package path inside the box. Child images are published Modal images named `devbox-ctf-toolbox`, `devbox-ctf-standard`, `devbox-ctf-forensics` and `devbox-ctf-rdp`. After changing `devbox_core/images.py`, republish them — otherwise spawns silently use the previous published image.

## GPU Options

Several DevBox types support optional GPU acceleration. Here's a quick comparison:

| GPU | Best For | VRAM |
|-----|----------|------|
| **T4** | Cost-effective inference, light workloads | 16 GB |
| **L4** | Newer architecture, better performance than T4 | 24 GB |
| **A10G** | Heavy workloads, more VRAM, highest performance | 24 GB |
| **L40S** | High-end AI workloads, largest VRAM | 48 GB |

> ⚠️ GPU usage incurs charges on your Modal account. See [modal.com/pricing](https://modal.com/pricing) for current rates.

For reference, Modal's free tier covers approximately **270 hours/month** of CPU-only usage. GPU hours are billed separately.

### CPU-only mode (no GPU payment method)

Modal validates every function in the app at startup — including GPU ones you never pick. If your account has no GPU payment method, run in CPU-only mode:

```bash
DEVBOX_CPU_ONLY=1 modal run devbox.py
```

On Windows PowerShell `DEVBOX_CPU_ONLY=1` creates a PowerShell variable, not an environment variable, so Modal never sees it. Set it in the environment instead:

```powershell
$env:DEVBOX_CPU_ONLY = "1"; modal run devbox.py
```

This skips registering the GPU launchers entirely, so validation never trips. GPU menu choices print a notice instead of failing. Unset the variable (default) and everything behaves as before.

### HTB VPN VM mode

The Standard DevBox and Forensics Analysis Box can launch as Modal VM Sandboxes
with one user-provided Hack The Box OpenVPN pack, or with both packs at once.
HTB serves Labs machines and Starting Point machines from different VPN
endpoints with different `.ovpn` files, so each one has its own Modal Secret.

```bash
# HTB Labs (Machines page)
modal secret create htb-vpn HTB_OVPN_CONFIG="$(cat ~/Downloads/htb-labs.ovpn)"

# HTB Starting Point (Starting Point page)
modal secret create htb-starting-point HTB_SP_OVPN_CONFIG="$(cat ~/Downloads/htb-starting-point.ovpn)"
```

The two secrets use different environment keys on purpose: Modal applies
secrets in order and a later secret overwrites an earlier one, so a shared key
would silently leave only one pack inside the box.

Choose HTB VPN VM mode from the Standard or Forensics launcher menu, then pick
the network:

| Choice | What the box connects to | Target range |
|--------|--------------------------|--------------|
| `1` (default) | HTB Labs | `10.10.x.x` |
| `2` | HTB Starting Point | `10.129.x.x` |
| `3` | Both, on `tun0` and `tun1` | both ranges |

Only the networks you select need a secret. If a selected secret or key is
missing, the launcher stops before creating the VM and prints the exact
`modal secret create` command to run.

#### Box names and Tailscale access

Every HTB VM Sandbox is given a name, so it no longer answers only to the
generic container hostname. After the network prompt the launcher asks:

```
🏷️  Name this box?
Name [devbox-htb-std-7f3a]:
```

Press Enter for the generated name, or type your own. The generated form is
`devbox-[htb-]<kind>-<shortid>`, for example `devbox-htb-std-7f3a` or
`devbox-htb-forensics-7f3a`. A typed name is lowercased and reduced to a
DNS-safe label, so `HTB Lab 3` becomes `htb-lab-3`.

The name is applied inside the VM, where the box has its own kernel:

| Surface | What it shows |
| --- | --- |
| `hostname`, `uname -n`, shell prompt | the DevBox name |
| `/etc/hostname`, `/etc/hosts` | the name, so `hostname -f` resolves |
| `/etc/devbox/name` | the name, read by tmux and helper scripts |
| login banner | the name in the `🏷️` row |
| tmux status bar | the name instead of the fixed session name |

To reach the box by name rather than by tunnel, give it a Tailscale identity.
Generate an **ephemeral + reusable** auth key in the Tailscale admin console
(Settings → Keys), then store it as a Modal Secret:

```bash
modal secret create tailscale-devbox-auth TS_AUTHKEY="tskey-auth-..."
```

The key is injected as `TS_AUTHKEY`, never written to `/data`, and redacted
from error output. Tailscale runs in kernel mode inside the VM, before the HTB
VPN connects. The HTB profile is a split tunnel (the default route stays on
`eth0`), so the two route tables coexist: the tailnet reaches the box, and the
box reaches the HTB lab ranges.

When Tailscale comes up, the connection block prints the short MagicDNS name
first, then the tailnet IP and the full DNS name:

```
🔗 Tailscale (recommended):
   SSH:        ssh root@devbox-htb-std-7f3a -p 22 -t "tmux attach -t devbox"
   Tailnet IP: 100.x.y.z
   Full DNS:   devbox-htb-std-7f3a.<tailnet>.ts.net

🚪 Modal tunnel (break-glass):
   SSH:        ssh root@<host> -p <port> -t "tmux attach -t devbox"
```

Tailscale is optional. If the secret is missing or enrollment fails, the box
still launches and the block shows only the Modal tunnel with a warning. The
tailnet reaches the box itself, never the HTB lab subnets: no routes are
advertised.

The VM waits for each tunnel's `Initialization Sequence Completed` message
before it starts SSH, OpenCode, or (for Forensics) the RDP desktop, so nothing
is exposed while the VPN is still negotiating. VM Sandboxes are CPU-only; GPU
launchers retain the existing Function-based behavior.

#### Forensics desktop (RDP)

Both Forensics boxes — the standalone Forensics Analysis box and the Forensics
HTB VM — run the same **XFCE desktop over RDP** as the RDP Desktop Box. Firefox
ships preinstalled, so HTB web targets open inside the desktop, with no separate
browser window and no extra port to expose.

When the box is ready it prints the address and the shared credentials:

```
📡 RDP Address: <host>:<port>
👤 Username: root
🔑 Password: devbox123
```

Connect with any RDP client (see the table above). The desktop counts as
activity: RDP, SSH, and an open OpenCode tab all reset the idle timer, so an
active analysis session is never shut down mid-task.

For the Forensics HTB VM specifically, the VPN comes up first: the launcher
waits for OpenVPN's `Initialization Sequence Completed`, then applies the
selected [RDP quality profile](#rdp-quality-profiles) and starts xrdp alongside
SSH and OpenCode. The profile prompt appears once, before the box is created,
and the connection block repeats the chosen settings.

#### Tooling shortcuts

The Forensics image wires its reverse-engineering toolchain into `PATH`, the
XFCE application menu, and the desktop, so no versioned path is needed:

| Command | What it does |
| --- | --- |
| `ghidra [file]` | Ghidra GUI, from any shell or the desktop icon |
| `ghidra-headless <Project> -import <file>` | `analyzeHeadless`, with projects kept under `/data/forensics/ghidra` |
| `jadx` / `jadx-gui [file]` | JADX CLI and GUI, both with the bundled JDK on `PATH` |
| `vol`, `vol3`, `vol.py` | Volatility 3 |
| `pspy` | `pspy64` |

Every new shell — SSH, the XFCE terminal, tmux panes — sources the JDK and
Ghidra environment automatically, and sets `ll`, `la`, and `volshell3`
aliases. Ghidra and JADX also get desktop icons and menu entries for `root`.

## Prerequisites

Before you can use this script, you need to have the following:

1.  **Python**: Python 3.10 or newer installed on your local machine.
2.  **Modal Account**: A free Modal account. You can sign up at [modal.com](https://modal.com/).
3.  **Modal CLI**: The `modal` Python library installed and configured.
    ```bash
    pip install modal
    modal setup
    ```
4.  **SSH Key Pair**: An SSH key pair generated on your local machine. If you don't have one, you can create it with:
    ```bash
    ssh-keygen -t rsa -b 4096
    ```
> This will work on both Windows, Mac & Linux Machines

## Setup

DevBox uses **Modal Secrets** to securely store your credentials. Here's what you need:

### Required: SSH Key

This is needed for **all** DevBox types. Without it, the container will still start but you won't be able to connect via SSH.

1. **Find your public key**: Your public key is usually at `~/.ssh/id_rsa.pub` (or `~/.ssh/id_ed25519.pub` if you use ed25519). Copy the entire content.

2. **Create the secret**:

```bash
modal secret create ssh-public-key PUBKEY="$(cat ~/.ssh/id_rsa.pub)"
```

> **Multiple devices?** Put one key per line under `PUBKEYS` — as many as you need:
>
> ```bash
> modal secret create ssh-public-key PUBKEYS="$(cat ~/.ssh/laptop.pub ~/.ssh/phone.pub)"
> ```
>
> Every key in the value is installed into `authorized_keys`. The old single-key `PUBKEY` still works.

### Optional: Gemini API Key

Only needed if you plan to use the **AI Coding Box** (OpenCode + Gemini CLI). If missing, Gemini CLI will prompt you for the key on first use — no hard crash.

Get your key from [Google AI Studio](https://aistudio.google.com/apikey), then:

```bash
modal secret create gemini-api-key GEMINI_API_KEY="your-api-key-here"
```

### Optional: EXA API Key

Only needed if you plan to use the **llama.cpp Research Center** with web search. If missing, EXA Search is disabled and the box prints a warning, but everything else works fine.

Get your key from [EXA Platform](https://exa.ai/), then:

```bash
modal secret create exa-api-key EXA_API_KEY="your-api-key-here"
```

## Connecting

After launching your DevBox, Modal will print the connection info once the container is ready. How you connect depends on which box type you chose:

### SSH (All Boxes)

Every DevBox supports SSH access. Once ready, you'll see:

```
🚀 Your DevBox is ready!
Paste this command into your terminal:
ssh root@<host> -p <port> -t "tmux attach -t devbox"
```

Just copy and paste that command into a new terminal window and you're in.

### RDP (RDP Desktop and Forensics boxes)

The RDP Desktop Box and both Forensics boxes give you a full XFCE graphical desktop. Once ready, you'll see:

```
============================================================
🖥️ Your RDP Desktop is ready!
============================================================

📡 RDP Address: <host>:<port>
👤 Username: root
🔑 Password: devbox123
📶 Quality: low (16-bit, 1024x768 forced, effects off, no wallpaper, audio off)
   mstsc:   1024x768, 16-bit, Low-speed broadband
   FreeRDP: /size:1024x768 /bpp:16 /network:modem

============================================================
```

Use those credentials with an RDP client:

| Platform | Recommended Client |
|----------|-------------------|
| **Android/iOS** | Haven SSH Client, aRDP, or Windows App |
| **Windows** | Built-in Remote Desktop (`mstsc.exe`) |
| **macOS** | [Microsoft Remote Desktop](https://apps.apple.com/app/microsoft-remote-desktop/id1295203466) (App Store) |
| **Linux** | [Remmina](https://remmina.org/) |

### RDP quality profiles

The RDP Desktop Box, the Forensics Function box, and the Forensics HTB VM all
ask for the same profile before launch. High is the default (press Enter).

| | High | Balanced | Low |
| --- | --- | --- | --- |
| Color depth (`max_bpp`) | 32-bit | 24-bit | 16-bit |
| Resolution | client native | 1280x720 | 1024x768 |
| XFCE compositing | on | on | off |
| Wallpaper | on | on | off (solid color) |
| RDP audio | on | on | off |
| Client hint | native, 32-bit, LAN | 1280x720, 24-bit, broadband | 1024x768, 16-bit, modem |

The profile is applied in two stages:

- **Before xrdp starts**, `max_bpp` is written to `/etc/xrdp/xrdp.ini` and the
  choice is recorded in `/run/devbox/rdp-quality`.
- **Inside the session**, `startxfce4-wrapper` runs
  `python3 -m runtime.rdp_quality session --part resolution`, which resizes the
  X display with `xrandr` (generating and adding a modeline with `cvt` when the
  size is not offered). Compositing and the backdrop are then set through
  `xfconf-query` by an XDG autostart entry (`devbox-rdp-quality.desktop`),
  because those settings only reach a live session once the session bus and
  xfdesktop exist.

Nothing is fatal. If `xrandr` cannot change the mode (an unsupported client, a
multi-monitor agent, or no connected output), the session keeps the client
resolution and logs the reason to `/tmp/rdp-quality.log`. The XFCE values
changed by the low profile are backed up to
`~/.config/xfce4/devbox-rdp-backup.json` and restored on the next
Balanced/High launch. The autostart entry retries for a few seconds and merges
new properties into the backup, so backdrops that xfdesktop publishes late are
still captured.

The printed quality block is the reliable fallback: set the same resolution
and color depth in the client. For FreeRDP, the exact flags are printed
(`/size:1024x768 /bpp:16 /network:modem`); for `mstsc`, use **Display →
Resolution**, the color-depth dropdown, and **Experience → Low-speed
broadband**.

Overrides for scripted launches:

```bash
RDP_QUALITY=low modal run devbox.py            # profile name
RDP_MAX_BPP=16 modal run devbox.py             # explicit depth, wins over the profile
DEVBOX_RDP_FORCE_RESOLUTION=0 modal run devbox.py   # keep the client resolution
```

### WebUI (llama.cpp Research Center)

The llama.cpp Research Center includes a built-in **WebUI** — a browser-based chat interface powered by llama-server's SvelteKit frontend. Once ready, you'll see:

```
🌐 WebUI: http://<host>:<port>
   (Open in browser for chat interface)
```

Just paste that URL into any modern browser (Chrome, Firefox, Safari, Edge) and you'll get a full chat interface with your selected model. No additional setup needed.

### OpenCode Web

The AI Coding Box and Forensics & Reverse Engineering Box print a web URL alongside the SSH command:

```
🤖 Your OpenCode environment is ready!
🌐 OpenCode web: http://<host>:<port>
🔐 SSH: ssh root@<host> -p <port> -t "tmux attach -t devbox"
```

Open the URL for the browser UI. From SSH you can attach a terminal TUI to the same backend with `opencode attach <printed OpenCode web URL>`, or run `opencode` directly for a local TUI session rooted at `/data`.

### Uploading files for the REA MCP

The Forensics & Reverse Engineering Box ships the REA MCP server (`rea mcp`). Targets should be placed under `/data/forensics/uploads` (persistent) so they remain available across relaunches.

Forensic targets can be copied into `/data/forensics/uploads` over SSH or through the Modal volume before launch.

**Before launch (manual):**
```bash
modal volume put my-dev-volume ./target /data/uploads/
```

**During runtime (immediate):**
```bash
scp -P <ssh_port> -r ./target root@<ssh_host>:/data/uploads/
```

Then reference the file in OpenCode/REA by its absolute path, e.g. `analyze /data/forensics/uploads/target`. REA reads absolute paths directly, so anything under `/data/forensics` is reachable.

### Native reverse engineering (REA)

The Forensics & Reverse Engineering Box ships REA 6.5.0 with a native decompiler stack pre-installed, so the `rea mcp` server can decompile binaries (not just static JS apps) out of the box:

- **Ghidra 12.1.4** (headless) — primary native decompiler. Env: `GHIDRA_INSTALL_DIR=/opt/ghidra/ghidra_12.1.4_PUBLIC`, `JAVA_HOME=/opt/java/temurin-21`.
- **Auxiliary tools:** `gdb`, `binwalk`, `tshark`, `wabt` (apt), `objdump`/`readelf`/`nm` (binutils), `jadx`, `apktool`, plus `jadx-headless-mcp` 0.7.1 (REA's Android analysis engine, wired via `REA_JADX_MCP_JAR`).
- **REA skill** is registered for OpenCode at build time; `rea doctor --client opencode` should report `ghidra: configured`.
- **Not available on this Linux box:** Hopper, IDA, Kuna (proprietary — bring your own via `HOPPER_LAUNCHER_PATH` / `REA_IDA_MCP_CONFIG` / `REA_KUNA_*`), Rizin/Cutter, and macOS-only capabilities (Mach-O UI inspection, asset catalogs, native Swift demangling).

Verify the setup on a running box:

```bash
modal container exec <id> -- sh -c 'rea doctor --client opencode'
```

### Alias for Quick Launch

To make launching your DevBox even faster, you can create an alias for the `modal run devbox.py` command in your shell configuration file (e.g., `.bashrc`, `.zshrc`, or PowerShell profile).

**For Bash/Zsh:**

Add the following line to your `~/.bashrc` or `~/.zshrc` file:

```bash
alias devbox="modal run -d /path/to/your/DevBox/devbox.py"
```

> Here i added the "-d" flag for the container to run in "detached" mode, when network hiccups occur, the instances are usually terminated when run with the normal "modal run devbox.py" command, but by using "modal run -d devbox.py" it runs without direct connection to your device, but uhm... Just don't forget to terminate when you're done 🙂

Remember to replace `/path/to/your/DevBox/` with the actual path to your `devbox.py` file. After saving, reload your shell configuration:

```bash
source ~/.bashrc  # or source ~/.zshrc
```

Now you can simply type `devbox` in your terminal to launch your DevBox.

**For PowerShell:**

Add the following lines to your PowerShell profile (you can open it by typing `$profile` and then `notepad $profile` in PowerShell):

```powershell
function Start-DevBox { modal run C:\path\to\your\DevBox\devbox.py }
Set-Alias -Name devbox -Value Start-DevBox
```

Remember to replace `C:\path\to\your\DevBox\devbox.py` with the actual path to your `devbox.py` file. After saving, restart PowerShell or run `. $profile`.

## Important Notes

### Storage

- **`/data` is persistent**: This is the only directory that survives between sessions. Save all your important work here.
- **`/root` is ephemeral**: Your home directory resets on every container start. Dotfiles, installed packages, and configs in `/root` will be wiped.

### Idle Timeouts

- **Standard boxes**: Auto-shutdown after **5 minutes** of no active SSH connection.
- **AI Coding and Forensics boxes**: Auto-shutdown after **30 minutes** with no SSH session, no OpenCode tab, and no RDP session. A background browser tab left open counts as activity.
- **llama.cpp Research Center**: Extended timeout of **1 hour** to accommodate long-running inference sessions.
- A countdown warning will appear in the terminal where you ran `modal run` before shutdown.

### First Build Time

The first run will take **30-45 minutes** to build the container image. Subsequent runs are instant — Modal caches the image so you're up and running in seconds.

### Cost Estimate

Running a Standard DevBox for 1 hour costs approximately **$0.20**. GPU usage incurs additional charges — see [modal.com/pricing](https://modal.com/pricing) for current rates.

### Cost Tracking

Every DevBox launch now records its resource allocation, wall-clock runtime, and an
estimated USD cost to the persistent volume:

```
/data/.cost/sessions/<timestamp>_<box>_<id>.json
```

View accumulated costs at any time:

```bash
modal run devbox.py::cost_report
# optional authoritative reconciliation against Modal's billing API:
modal run devbox.py::cost_report --reconcile
```

Estimates are based on Modal's published per-second rates (see
`devbox_core/config.py`: `MODAL_PRICING_VERSION`, `get_pricing()`,
`estimate_cost_usd()`). They are estimates only — Modal bills on
max(requested, used) resources plus a default 60 s scaledown window. Use
`--reconcile` (or `modal billing report`) for authoritative numbers.

### Modal Platform Constraints

Modal containers run in a sandboxed environment. Here are some things to be aware of:

- **Init system**: Containers use `dumb-init`, not `systemd`. You won't have systemd services available.

  ```sh
  root@modal:/data# ps -p 1 -o comm=
  dumb-init
  root@modal:/data#
  ```

- **No virtualization**: Containers don't have access to `/dev/kvm`, so you can't run VMs or nested virtualization.

- **No Docker/containerd**: Running Docker or containerd inside a Modal container is not supported.

- **No Unix sockets**: Modal doesn't support Unix sockets. This means services like MariaDB that rely on them won't work out of the box.

- **No Homebrew**: `brew` does not work inside Modal containers.

- **No `sudo` by default**: You're already running as `root`, so `sudo` isn't needed (or installed by default).

- **`htop` readings**: Modal containers run on massive shared instances. `htop` shows host-level resource usage, not your container's allocated resources. Don't trust the CPU/RAM percentages you see there.

### Secrets — How They Work

DevBox uses Modal Secrets to securely pass credentials into containers at runtime. Here's the flow:

1. You create secrets locally with `modal secret create <name> KEY="value"`
2. Modal stores them encrypted and injects them as environment variables inside the container
3. DevBox code reads them via `os.environ.get()` — they never appear in your code

| Secret | Env Var | Required For | If Missing |
|--------|---------|-------------|------------|
| `ssh-public-key` | `PUBKEY` | All boxes | Container starts, but you can't SSH in |
| `gemini-api-key` | `GEMINI_API_KEY` | AI Coding Box | Gemini CLI prompts for key on first use |
| `exa-api-key` | `EXA_API_KEY` | llama.cpp Research Center | EXA Search disabled, everything else works |
| `opencode-server-password` | `OPENCODE_SERVER_PASSWORD` | AI Coding and Forensics boxes (optional) | No password auth; tunnel URL is the only secret |
| `tailscale-devbox-auth` | `TS_AUTHKEY` | HTB VM boxes (optional) | Box still launches on the Modal tunnel, with a warning |

### Understanding GGUF Model Names

If you're using the llama.cpp Research Center, you'll see model filenames like `gemma-3-4b-it-Q4_K_S.gguf`. Here's what each part means:

| Part | Meaning | Example |
|------|---------|---------|
| **Model family** | The base model | `gemma-3`, `qwen2.5-coder` |
| **Version** | Model generation | `3`, `2.5` |
| **Parameter count** | Model size | `4b` (4 billion), `7b` (7 billion) |
| **Tuning** | Training type | `it` (instruction-tuned), blank (base) |
| **Quantization** | Compression level | `Q4_K_S` (4-bit, small), `Q5_K_M` (5-bit, medium) |

Lower quantization = smaller file, faster inference, slightly lower quality. Higher quantization = better quality but needs more RAM.

## Troubleshooting

### "Secret not found" errors

Make sure you've created all the required secrets. Run `modal secret list` to check what's stored. If a secret is missing, recreate it with the `modal secret create` commands from the Setup section.

### SSH key not working or stale keys

If you've regenerated your SSH key or it's just not connecting, old keys might be lingering on Modal's side. Delete the stale secret and reinsert it:

```bash
modal secret delete ssh-public-key
modal secret create ssh-public-key PUBKEY="$(cat ~/.ssh/id_rsa.pub)"
```

### First build taking forever

Yep, that's normal. The first run takes 30-45 minutes because Modal is building the container image from scratch. Grab a coffee, stretch your legs — subsequent runs will be instant.

### Container terminated unexpectedly

Usually caused by network hiccups on your end. If you're running in attached mode (`modal run devbox.py`), a dropped connection can kill the container. Try running in detached mode instead:

```bash
modal run -d devbox.py
```

Just don't forget to terminate it when you're done 🙂

### RDP not connecting

Double-check the address, username, and password printed when the container started. Make sure your RDP client is connecting to the right port. If you're on mobile, try a different client — some can be finicky.

### llama.cpp model download fails

Check your internet connection and make sure the HuggingFace URL is valid. Some models require you to be logged in to HuggingFace — if it's a gated model, you'll need to set up HF token authentication. Try a different model from the catalog first to isolate the issue.

### "Payment method" errors on GPU functions

If you see `Please add a payment method to use A10G GPU functions` (or similar for T4/L4), Modal is validating the GPU launchers at app startup — even if you only wanted a CPU box. Either add a payment method, or run in [CPU-only mode](#cpu-only-mode-no-gpu-payment-method):

```bash
DEVBOX_CPU_ONLY=1 modal run devbox.py
```

On Windows PowerShell the assignment must target the environment:

```powershell
$env:DEVBOX_CPU_ONLY = "1"; modal run devbox.py
```

## Architecture

The codebase is organized into domain packages. Entrypoints stay at the root so Modal commands don't change (`modal run devbox.py`, `modal deploy hermes_app.py`):

| Path | Purpose |
|------|---------|
| `devbox.py` | Main launcher — interactive menu, Modal function definitions, entry point |
| `hermes_app.py` | Hermes gateway + dashboard app (separate Modal App, own schedule and URL) |
| `devbox_core/config.py` | Resource allocations (CPU, memory, timeouts), package lists, GPU configs, prohibited-package denylist |
| `devbox_core/images.py` | Container image definitions for all DevBox types |
| `runtime/shared_runtime.py` | Shared runtime logic — SSH/RDP idle monitoring, auto-shutdown, connection output |
| `runtime/utils.py` | SSH key injection utility (+ system info) |
| `runtime/gpu_utils.py` | GPU configuration helpers and base GPU launch args |
| `runtime/persistence_utils.py` | Symlink management for dotfiles persistence across sessions |
| `runtime/backup_utils.py` | Backup registration and data persistence helpers |
| `runtime/htb_vm.py` | Modal VM Sandbox launcher for HTB VPN mode (SSH, OpenCode, RDP) |
| `runtime/rdp_quality.py` | RDP quality profiles: `xrdp.ini`, `xrandr` mode, XFCE effects, audio gate |
| `devbox_core/box_identity.py` | Box naming, hostname rewriting, and the shared login banner |
| `runtime/tailscale_runtime.py` | Starts `tailscaled`, enrolls the box, and reads its MagicDNS name and address back |
| `integrations/exa_helper.py` | EXA Search integration for llama.cpp Research Center |
| `integrations/exa_proxy.py` | EXA reverse proxy (browser port → llama-server) with tool-call loop |
| `ui/ui_utils.py` | UI helper functions — `create_box()`, `show_spinner()` |
| `ui/quotes_loader.py` | Random motivational quotes displayed at launcher startup |
| `ui/quotes.json` | Quote catalog loaded by `quotes_loader.py` |
| `tests/test_opencode.py` | Structural tests for the OpenCode box (no Modal credentials needed) |
| `tests/test_hermes_app.py` | Structural tests for the Hermes gateway app (no Modal credentials needed) |
| `tests/test_image_packaging.py` | Structural tests that every runtime/UI module is packaged into the images |
| `tests/test_rdp_session.py` | Structural tests for RDP session startup, persistence-safe dirs, and idle detection |
| `tests/test_forensic_desktop.py` | Structural tests for the RDP-backed Forensics desktop and HTB VM |
| `tests/test_rdp_quality.py` | Unit tests for the RDP quality profiles, `xrdp.ini`, `xrandr`, XFCE backup/restore, and CLI |
| `tests/test_rdp_menu.py` | Behavioural tests for the Low/Balanced/High prompt and launcher forwarding |
| `tests/test_tailscale.py` | Structural tests for the pinned Tailscale image layer and runtime |
| `tests/test_htb_identity.py` | Structural tests for HTB box naming, identity, and Tailscale wiring |
| `tests/test_banners.py` | Structural tests for the shared login banner and the tmux name label |
| `tests/test_wpscan.py` | Structural tests for the WPScan/Ruby stack in the Forensics image |

## Roadmap

See [ROADMAP.md](ROADMAP.md) for planned improvements and future work.

## Contributing

The project is open to contributions and optimizations. No formal guidelines yet — just make sure your changes work and don't break existing functionality. If you want to add a new DevBox type, look at how the existing ones are defined in `devbox.py` and `images.py` — they follow a consistent pattern.

## Thanks & Inspirations

- Using Google's Colaboratory as a VPS - [Ragug/colab-as-Vps](https://github.com/Ragug/colab-as-Vps)
- OpenCode and Oh-My-Opencode for programming assistance for tough concepts - [anomalyco/opencode](https://github.com/anomalyco/opencode) | [code-yeongyu/oh-my-opencode](https://github.com/code-yeongyu/oh-my-opencode)

## The Project Is Open To Your Contributions And Or Optimizations 🙏
