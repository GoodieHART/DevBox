"""
Docker image definitions for DevBox Launcher.

This module provides centralized image definitions with inheritance patterns
to eliminate code duplication and standardize base configurations.

Every ``add_local_python_source`` call passes ``copy=True``. A Modal Function
receives those modules as serve mounts, but a VM Sandbox does not, so a mounted
module is missing inside the box. The HTB VM runs the identity step and the
Tailscale runtime from these modules; baked sources are the only way they
import there.

Author: GoodieHART
"""

import modal
import os
from devbox_core.config import (
    CORE_DEV_PACKAGES,
    EXTENDED_DEV_PACKAGES,
    LLAMACPP_VERSION,
    DOWNLOAD_APT_PACKAGES,
    DOWNLOAD_PIP_PACKAGES,
    NODE_MAJOR_VERSION,
    REA_AGENTS_VERSION,
    JADX_HEADLESS_MCP_VERSION,
    GHIDRA_VERSION,
    GHIDRA_BUILD,
    TEMURIN_JDK_VERSION,
    JADX_VERSION,
    APKTOOL_VERSION,
    OPENCODE_VERSION,
    PSPY_VERSION,
    ZSH_COMPLETIONS_VERSION,
    TAILSCALE_SHA256,
    TAILSCALE_TARBALL_URL,
    TAILSCALE_BIN,
    TAILSCALED_BIN,
    RDP_PASSWORD,
    RDP_USER,
    FORENSIC_APT_PACKAGES,
    FORENSIC_PIP_PACKAGES,
    GHIDRA_PROJECTS_DIR,
    WPSCAN_VERSION,
    WORDPRESS_APT_PACKAGES,
    WORDPRESS_GEM_PACKAGES,
    validate_prohibited_packages,
)

# Absolute path to the directory containing this file (for add_local_file references)
_IMAGES_DIR = os.path.dirname(os.path.abspath(__file__))


def _apt_install(image: modal.Image, *packages: str) -> modal.Image:
    """apt_install with a denylist guard, so a prohibited package is never
    baked into a published DevBox image."""
    validate_prohibited_packages(packages)
    return image.apt_install(*packages)


def _tailscale_layer(image: modal.Image) -> modal.Image:
    """Bake the Tailscale client into an image.

    The client is a pinned static tarball, so nothing here depends on the
    distribution's package manager, and the SHA-256 is checked while the image
    is built.

    `iptables` belongs to the layer: `NetfilterMode` defaults to on and the
    netfilter rules that make inbound tailnet traffic work need it.

    The layer has no add_local_* call. Modal rejects build steps after a
    local-file mount, so every concrete image appends those last.
    """
    return (
        # curl verifies the download over TLS, so ca-certificates is needed;
        # tar is not guaranteed in a slim base image.
        _apt_install(image, "iptables", "ca-certificates", "tar")
        .run_commands(
            f"curl -fsSL -o /tmp/tailscale.tgz {TAILSCALE_TARBALL_URL}",
            f"echo '{TAILSCALE_SHA256}  /tmp/tailscale.tgz' | sha256sum -c -",
            "mkdir -p /tmp/tailscale",
            # The tarball root is tailscale_<version>_amd64/.
            "tar -xzf /tmp/tailscale.tgz -C /tmp/tailscale --strip-components=1",
            f"install -m 755 /tmp/tailscale/tailscale {TAILSCALE_BIN}",
            f"install -m 755 /tmp/tailscale/tailscaled {TAILSCALED_BIN}",
            "rm -rf /tmp/tailscale /tmp/tailscale.tgz",
            # Directory for the daemon socket the runtime connects to.
            "mkdir -p /run/tailscale",
        )
    )


def get_ssh_setup_commands():
    """
    Get standardized SSH setup commands for all DevBox images.

    Returns:
        list: SSH configuration commands
    """
    return [
        "mkdir -p /root/.ssh",
        "chmod 700 /root/.ssh",
        "touch /root/.ssh/authorized_keys",
        "chmod 600 /root/.ssh/authorized_keys",
        "mkdir -p /var/run/sshd",
        "echo 'PubkeyAuthentication yes' >> /etc/ssh/sshd_config",
        "echo 'PasswordAuthentication no' >> /etc/ssh/sshd_config",
        "echo 'PermitRootLogin prohibit-password' >> /etc/ssh/sshd_config",
        "echo 'AuthorizedKeysFile .ssh/authorized_keys' >> /etc/ssh/sshd_config",
    ]


def create_base_devbox_image(python_version="3.10"):
    """
    Create base DevBox image with common development tools and SSH setup.

    Args:
        python_version: Python version to install (default: "3.10")

    Returns:
        modal.Image: Base DevBox image with SSH and core tools
    """
    return (
        _tailscale_layer(
            _apt_install(
                modal.Image.debian_slim(python_version=python_version),
                *CORE_DEV_PACKAGES, *EXTENDED_DEV_PACKAGES, *DOWNLOAD_APT_PACKAGES,
            )
        )
        .pip_install(*DOWNLOAD_PIP_PACKAGES)
        .run_commands(
            *get_ssh_setup_commands(),
            # Install Starship prompt (pinned version)
            "curl -sSLO https://github.com/starship/starship/releases/download/v1.22.1/starship-x86_64-unknown-linux-gnu.tar.gz",
            "tar -xzf starship-x86_64-unknown-linux-gnu.tar.gz -C /usr/local/bin/",
            "rm starship-x86_64-unknown-linux-gnu.tar.gz",
            # Debian has no zsh-completions package, so pin the tarball.
            f"curl -fsSL -o /tmp/zsh-completions.tar.gz https://github.com/zsh-users/zsh-completions/archive/refs/tags/{ZSH_COMPLETIONS_VERSION}.tar.gz",
            f"mkdir -p /usr/share/zsh-completions && tar -xzf /tmp/zsh-completions.tar.gz -C /usr/share/zsh-completions --strip-components=2 zsh-completions-{ZSH_COMPLETIONS_VERSION}/src && rm /tmp/zsh-completions.tar.gz",
            # Create starship init script (interactive only)
            "printf '%s\\n' 'if command -v starship &> /dev/null && [ -t 0 ]; then' '  eval \"$(starship init bash)\"' 'fi' > /etc/profile.d/starship.sh",
            # Create devbox-banner display script
            "cat > /etc/profile.d/devbox-banner.sh << 'BANNER_EOF'\n"
            "if [ -t 0 ] && [ -f /etc/devbox-banner ]; then\n"
            "  clear\n"
            "  cat /etc/devbox-banner\n"
            "  [ -d /data ] && cd /data\n"
            "fi\n"
            "BANNER_EOF",
            # zsh ignores /etc/profile.d, so it needs its own global rc.
            "grep -q 'devbox/zshrc' /etc/zsh/zshrc || printf '%s\\n' '[ -r /etc/devbox/zshrc ] && . /etc/devbox/zshrc' >> /etc/zsh/zshrc",
            "chsh -s /usr/bin/zsh root",
        )
        .add_local_file(
            os.path.join(_IMAGES_DIR, "..", "integrations", "dove.py"),
            "/usr/local/bin/dove",
            copy=True,
        )
        .run_commands("chmod 755 /usr/local/bin/dove")
        # Shared tmux bootstrap for the Function runtimes and the HTB VM.
        # copy=True: callers chain build steps after add_local_* on these images.
        .add_local_file(
            os.path.join(_IMAGES_DIR, "..", "integrations", "devbox-tmux.sh"),
            "/usr/local/bin/devbox-tmux",
            copy=True,
        )
        .run_commands("chmod 755 /usr/local/bin/devbox-tmux")
        .add_local_file(
            os.path.join(_IMAGES_DIR, "..", "integrations", "zshrc"),
            "/etc/devbox/zshrc",
            copy=True,
        )
    )


def create_base_minimal_image(python_version="3.10"):
    """
    Create minimal base image with SSH setup only.

    Args:
        python_version: Python version to install (default: "3.10")

    Returns:
        modal.Image: Minimal base image with SSH only
    """
    return (
        _tailscale_layer(
            _apt_install(
                modal.Image.debian_slim(python_version=python_version),
                *CORE_DEV_PACKAGES, *DOWNLOAD_APT_PACKAGES,
            )
        )
        .pip_install(*DOWNLOAD_PIP_PACKAGES)
        .run_commands(
            *get_ssh_setup_commands(),
            # Install Starship prompt (pinned version)
            "curl -sSLO https://github.com/starship/starship/releases/download/v1.22.1/starship-x86_64-unknown-linux-gnu.tar.gz",
            "tar -xzf starship-x86_64-unknown-linux-gnu.tar.gz -C /usr/local/bin/",
            "rm starship-x86_64-unknown-linux-gnu.tar.gz",
            # Debian has no zsh-completions package, so pin the tarball.
            f"curl -fsSL -o /tmp/zsh-completions.tar.gz https://github.com/zsh-users/zsh-completions/archive/refs/tags/{ZSH_COMPLETIONS_VERSION}.tar.gz",
            f"mkdir -p /usr/share/zsh-completions && tar -xzf /tmp/zsh-completions.tar.gz -C /usr/share/zsh-completions --strip-components=2 zsh-completions-{ZSH_COMPLETIONS_VERSION}/src && rm /tmp/zsh-completions.tar.gz",
            # Create starship init script (interactive only)
            "printf '%s\\n' 'if command -v starship &> /dev/null && [ -t 0 ]; then' '  eval \"$(starship init bash)\"' 'fi' > /etc/profile.d/starship.sh",
            # Create devbox-banner display script
            "cat > /etc/profile.d/devbox-banner.sh << 'BANNER_EOF'\n"
            "if [ -t 0 ] && [ -f /etc/devbox-banner ]; then\n"
            "  clear\n"
            "  cat /etc/devbox-banner\n"
            "  [ -d /data ] && cd /data\n"
            "fi\n"
            "BANNER_EOF",
            # zsh ignores /etc/profile.d, so it needs its own global rc.
            "grep -q 'devbox/zshrc' /etc/zsh/zshrc || printf '%s\\n' '[ -r /etc/devbox/zshrc ] && . /etc/devbox/zshrc' >> /etc/zsh/zshrc",
            "chsh -s /usr/bin/zsh root",
        )
        .add_local_file(
            os.path.join(_IMAGES_DIR, "..", "integrations", "dove.py"),
            "/usr/local/bin/dove",
            copy=True,
        )
        .run_commands("chmod 755 /usr/local/bin/dove")
        # Shared tmux bootstrap for the Function runtimes and the HTB VM.
        # copy=True: callers chain build steps after add_local_* on these images.
        .add_local_file(
            os.path.join(_IMAGES_DIR, "..", "integrations", "devbox-tmux.sh"),
            "/usr/local/bin/devbox-tmux",
            copy=True,
        )
        .run_commands("chmod 755 /usr/local/bin/devbox-tmux")
        .add_local_file(
            os.path.join(_IMAGES_DIR, "..", "integrations", "zshrc"),
            "/etc/devbox/zshrc",
            copy=True,
        )
    )


# Standard DevBox images using inheritance
standard_devbox_image = (
    create_base_devbox_image()
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "tmux.conf"), "/etc/devbox/tmux.conf", copy=True)
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "ui", "quotes.json"), "/etc/quotes.json", copy=True)
    .add_local_python_source(
        "devbox_core.images", "runtime.shared_runtime", "runtime.utils", "devbox_core.config",
        "runtime.persistence_utils", "runtime.backup_utils", "runtime.cost_tracker", "runtime.htb_vm", "ui.quotes_loader",
        "runtime.tailscale_runtime", "runtime.rdp_quality", "devbox_core.box_identity",
        copy=True,
    )
)

# Child image for the in-box CTF manager. Built from the same base as the
# standard box so build steps precede the local-file mounts.
ctf_toolbox_image = (
    _apt_install(
        create_base_devbox_image(),
        "nmap", "netcat-openbsd", "socat", "tcpdump", "dnsutils", "iputils-ping",
    )
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "tmux.conf"), "/etc/devbox/tmux.conf", copy=True)
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "ui", "quotes.json"), "/etc/quotes.json", copy=True)
    .add_local_python_source(
        "devbox_core.images", "runtime.shared_runtime", "runtime.utils", "devbox_core.config",
        "runtime.persistence_utils", "runtime.backup_utils", "runtime.cost_tracker", "ui.quotes_loader",
        "runtime.tailscale_runtime", "devbox_core.box_identity", "runtime.rdp_quality",
        copy=True,
    )
)

cuda_devbox_image = (
    # Starts from the NVIDIA registry, so it cannot use the base builders and
    # needs its own copy of the Tailscale layer.
    _tailscale_layer(
        _apt_install(
            modal.Image.from_registry(
                "nvidia/cuda:12.1.1-devel-ubuntu22.04",
                add_python="3.11"
            ),
            *CORE_DEV_PACKAGES,
            *DOWNLOAD_APT_PACKAGES,
            "nano",
            "libcudnn9-cuda-12",
            "libcudnn9-dev-cuda-12",
        )
    )
    .run_commands(
        *get_ssh_setup_commands(),
        # Ubuntu ships zsh-completions, but pin the tarball so both bases match.
        f"curl -fsSL -o /tmp/zsh-completions.tar.gz https://github.com/zsh-users/zsh-completions/archive/refs/tags/{ZSH_COMPLETIONS_VERSION}.tar.gz",
        f"mkdir -p /usr/share/zsh-completions && tar -xzf /tmp/zsh-completions.tar.gz -C /usr/share/zsh-completions --strip-components=2 zsh-completions-{ZSH_COMPLETIONS_VERSION}/src && rm /tmp/zsh-completions.tar.gz",
        "grep -q 'devbox/zshrc' /etc/zsh/zshrc || printf '%s\\n' '[ -r /etc/devbox/zshrc ] && . /etc/devbox/zshrc' >> /etc/zsh/zshrc",
        "chsh -s /usr/bin/zsh root",
    )
    .pip_install(*DOWNLOAD_PIP_PACKAGES)
    .add_local_file(
        os.path.join(_IMAGES_DIR, "..", "integrations", "dove.py"),
        "/usr/local/bin/dove",
        copy=True,
    )
    .run_commands("chmod 755 /usr/local/bin/dove")
    # Starts from the NVIDIA registry, so it needs its own copy of the helper.
    .add_local_file(
        os.path.join(_IMAGES_DIR, "..", "integrations", "devbox-tmux.sh"),
        "/usr/local/bin/devbox-tmux",
        copy=True,
    )
    .run_commands("chmod 755 /usr/local/bin/devbox-tmux")
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "tmux.conf"), "/etc/devbox/tmux.conf", copy=True)
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "ui", "quotes.json"), "/etc/quotes.json", copy=True)
    .add_local_file(
        os.path.join(_IMAGES_DIR, "..", "integrations", "zshrc"),
        "/etc/devbox/zshrc",
        copy=True,
    )
    .add_local_python_source(
        "devbox_core.images", "runtime.shared_runtime", "runtime.utils", "devbox_core.config",
        "runtime.persistence_utils", "runtime.backup_utils", "runtime.cost_tracker", "runtime.htb_vm", "ui.quotes_loader",
        "runtime.tailscale_runtime", "runtime.rdp_quality", "devbox_core.box_identity",
        copy=True,
    )
)

assisted_coding_image = (
    create_base_minimal_image()
    .run_commands(
        f"curl -fsSL https://deb.nodesource.com/setup_{NODE_MAJOR_VERSION}.x | bash -",
        "apt-get install -y nodejs",
        "mkdir -p /root/.config/opencode /root/.local/share/opencode /root/.cache/opencode",
        # Install OpenCode and Gemini CLI
        "npm install -g @google/gemini-cli",
        f"curl -fsSL https://opencode.ai/install | bash -s -- --version {OPENCODE_VERSION}",
        "ln -sf /root/.opencode/bin/opencode /usr/local/bin/opencode",
        *get_ssh_setup_commands()
    )
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "tmux.conf"), "/etc/devbox/tmux.conf", copy=True)
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "ui", "quotes.json"), "/etc/quotes.json", copy=True)
    .add_local_python_source(
        "devbox_core.images", "runtime.shared_runtime", "runtime.utils", "devbox_core.config",
        "runtime.persistence_utils", "runtime.backup_utils", "runtime.cost_tracker", "runtime.htb_vm", "ui.quotes_loader",
        "runtime.tailscale_runtime", "runtime.rdp_quality", "devbox_core.box_identity",
        copy=True,
    )
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "opencode-coding.json"), "/etc/devbox/opencode.json")
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "opencode-coding.json"), "/etc/devbox/opencode-coding.json")
)

# Shared xrdp + XFCE desktop layer for the RDP Desktop Box and both Forensics
# boxes. Carries no add_local_* calls: Modal rejects build steps after a
# local-file mount, so each concrete image appends those last.
_rdp_desktop_layer = (
    _apt_install(
        create_base_devbox_image(),
        "xrdp",
        "xfce4",
        "xfce4-goodies",
        "xorgxrdp",
        "dbus-x11",
        "xorg",
        "x11-xserver-utils",
        "xfconf",
        "tightvncserver",
    )
    .run_commands(
        "mkdir -p /var/run/xrdp",
        "chmod 755 /etc/xrdp",
        # Debian bookworm backports provides PipeWire xrdp audio modules.
        "echo 'deb http://deb.debian.org/debian bookworm-backports main contrib non-free' > /etc/apt/sources.list.d/bookworm-backports.list",
        "apt-get update",
        "apt-get install -y -t bookworm-backports pipewire pipewire-pulse wireplumber pipewire-alsa pipewire-module-xrdp",
        # Create XFCE environment wrapper for proper XDG setup
        "echo '#!/bin/bash' > /usr/local/bin/startxfce4-wrapper",
        "echo '# XFCE RDP Wrapper with proper environment' >> /usr/local/bin/startxfce4-wrapper",
        "echo '' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'export XDG_CONFIG_DIRS=/etc/xdg' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'export XDG_DATA_DIRS=/usr/local/share:/usr/share' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'export XDG_RUNTIME_DIR=/tmp/xdg-runtime' >> /usr/local/bin/startxfce4-wrapper",
        "echo '' >> /usr/local/bin/startxfce4-wrapper",
        "echo '# Ensure runtime directory exists' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'mkdir -p /tmp/xdg-runtime' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'chmod 700 /tmp/xdg-runtime' >> /usr/local/bin/startxfce4-wrapper",
        "echo '' >> /usr/local/bin/startxfce4-wrapper",
        "echo '# Apply the RDP quality profile: the display mode only, since the' >> /usr/local/bin/startxfce4-wrapper",
        "echo '# XFCE stage needs the session bus and runs from XDG autostart.' >> /usr/local/bin/startxfce4-wrapper",
        "echo '( cd /root && python3 -m runtime.rdp_quality session --part resolution --home /root ) >>/tmp/rdp-quality.log 2>&1 || true' >> /usr/local/bin/startxfce4-wrapper",
        "echo '' >> /usr/local/bin/startxfce4-wrapper",
        "echo '# Start XFCE with proper environment' >> /usr/local/bin/startxfce4-wrapper",
        "echo '' >> /usr/local/bin/startxfce4-wrapper",
        "echo '# Start PipeWire for RDP audio output only' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'if ! pgrep -u root -x pipewire >/dev/null 2>&1; then' >> /usr/local/bin/startxfce4-wrapper",
        "echo '  pipewire >/tmp/pipewire.log 2>&1 &' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'fi' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'if ! pgrep -u root -x wireplumber >/dev/null 2>&1; then' >> /usr/local/bin/startxfce4-wrapper",
        "echo '  wireplumber >/tmp/wireplumber.log 2>&1 &' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'fi' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'if ! pgrep -u root -x pipewire-pulse >/dev/null 2>&1; then' >> /usr/local/bin/startxfce4-wrapper",
        "echo '  pipewire-pulse >/tmp/pipewire-pulse.log 2>&1 &' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'fi' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'sleep 0.5' >> /usr/local/bin/startxfce4-wrapper",
        "echo 'exec startxfce4' >> /usr/local/bin/startxfce4-wrapper",
        "chmod +x /usr/local/bin/startxfce4-wrapper",
        # The XFCE stage of a profile must run inside the session: only there do
        # the session bus and xfdesktop's RDP backdrop properties exist. The
        # retries cover xfdesktop creating those properties a moment later.
        "printf '#!/bin/sh\\nsleep 3\\ncd /root || exit 0\\npython3 -m runtime.rdp_quality session --part xfce --home /root --retries 4 --delay 2 >>/tmp/rdp-quality.log 2>&1 || true\\n' > /usr/local/bin/devbox-rdp-xfce",
        "chmod +x /usr/local/bin/devbox-rdp-xfce",
        "mkdir -p /etc/xdg/autostart",
        "printf '[Desktop Entry]\\nType=Application\\nName=DevBox RDP quality\\nComment=Apply the selected RDP profile to the XFCE session\\nExec=/usr/local/bin/devbox-rdp-xfce\\nTerminal=false\\nNoDisplay=true\\nX-GNOME-Autostart-enabled=true\\n' > /etc/xdg/autostart/devbox-rdp-quality.desktop",
        # Configure XFCE session using wrapper
        "printf '#!/bin/sh\\nexec /usr/local/bin/startxfce4-wrapper\\n' > /etc/skel/.xsession",
        "chmod +x /etc/skel/.xsession",
        # /etc/skel only reaches *new* users, so root keeps its own launcher.
        # This one is also re-installed at runtime, after the backup restore.
        "printf '#!/bin/sh\\nexec /usr/local/bin/startxfce4-wrapper\\n' > /root/.xsession",
        "chmod +x /root/.xsession",
        # Create basic XFCE config directory structure
        "mkdir -p /etc/skel/.config/xfce4",
        "mkdir -p /etc/skel/.cache/sessions",
        # Output-only xrdp audio: do not load module-xrdp-source.
        '''cat > /etc/xrdp/load_pw_modules.sh <<'EOF'
#!/bin/sh
# The low-bandwidth profile turns RDP audio off: no sink means no stream.
if [ "$(cat /run/devbox/rdp-quality 2>/dev/null)" = "low" ] || [ "${RDP_QUALITY:-}" = "low" ]; then
  echo 'RDP audio disabled by the low quality profile'
  exit 0
fi
if ! command -v pw-cli >/dev/null; then
  echo 'pw-cli not found, exiting'
  exit 0
fi
if ! pw-cli quit >/dev/null 2>&1; then
  echo 'PipeWire server is not running, exiting'
  exit 0
fi
if [ -n "$XRDP_SESSION" -a -n "$XRDP_SOCKET_PATH" ]; then
  OBJECT_IDS=$(pw-cli ls Node 2>/dev/null | sed -e 's/^[^a-z]//' | grep -w '^id' | sed -e 's/^[^0-9]*//' -e 's/[^0-9]/-/' | cut -d- -f1)
  for OBJECT_ID in $OBJECT_IDS; do
    NODE_NAME=$(pw-cli info $OBJECT_ID 2>/dev/null | grep -w 'node.name' | cut -d '"' -f2)
    if [ "$NODE_NAME" = 'xrdp-sink' ]; then
      pw-cli destroy $OBJECT_ID >/dev/null 2>&1
    fi
  done
  export PIPEWIRE_LOG_SYSTEMD=false
  export PIPEWIRE_DEBUG=1
  QUANTUMVAL=2048
  QUANTUMVAL2=$((QUANTUMVAL * 2))
  pw-cli -m -d load-module libpipewire-module-xrdp sink.node.latency=$QUANTUMVAL sink.stream.props={node.name=xrdp-sink} >/dev/null 2>&1 &
  sleep 1
  pw-metadata -n settings 0 clock.force-quantum $QUANTUMVAL >/dev/null 2>&1
  pw-metadata -n settings 0 default.clock.force-quantum $QUANTUMVAL2 >/dev/null 2>&1
  pw-metadata -n settings 0 default.clock.quantum $QUANTUMVAL2 >/dev/null 2>&1
  pw-metadata -n settings 0 default.clock.min-quantum $QUANTUMVAL2 >/dev/null 2>&1
  pw-metadata -n settings 0 default.clock.rate 44100 >/dev/null 2>&1
  if command -v pactl >/dev/null; then
    pactl set-default-sink xrdp-sink >/dev/null 2>&1
  fi
fi
exit 0
EOF
''',
        "chmod +x /etc/xrdp/load_pw_modules.sh",
        # Set root password for RDP (needed for desktop)
        f'echo "{RDP_USER}:{RDP_PASSWORD}" | chpasswd',
        *get_ssh_setup_commands()
    )
)


def _forensic_shortcut_commands() -> list[str]:
    """PATH wrappers, desktop entries, and shell setup for the forensic toolchain.

    Files are written with printf because Modal parses run_commands as
    Dockerfile lines, where a heredoc body is not valid.
    """

    def shell_quote(line: str) -> str:
        return "'" + line.replace("'", "'\\''") + "'"

    def write(path: str, *lines: str, mode: str = "644") -> str:
        body = " ".join(shell_quote(line) for line in lines)
        return f"printf '%s\\n' {body} > {path} && chmod {mode} {path}"

    ghidra_home = f"/opt/ghidra/ghidra_{GHIDRA_VERSION}_PUBLIC"
    java_home = 'export JAVA_HOME="${JAVA_HOME:-/opt/java/temurin-21}"'
    ghidra_env = 'export GHIDRA_INSTALL_DIR="${GHIDRA_INSTALL_DIR:-%s}"' % ghidra_home
    jadx_env = [
        "#!/bin/sh",
        java_home,
        'export PATH="$JAVA_HOME/bin:$PATH"',
    ]

    wrappers = {
        "ghidra": [
            "#!/bin/sh",
            java_home,
            ghidra_env,
            'exec "$GHIDRA_INSTALL_DIR/ghidraRun" "$@"',
        ],
        "ghidra-headless": [
            "#!/bin/sh",
            java_home,
            ghidra_env,
            f"mkdir -p {GHIDRA_PROJECTS_DIR}",
            f'exec "$GHIDRA_INSTALL_DIR/support/analyzeHeadless" {GHIDRA_PROJECTS_DIR} "$@"',
        ],
        "jadx": jadx_env + ['exec /opt/jadx/bin/jadx "$@"'],
        "jadx-gui": jadx_env + ['exec /opt/jadx/bin/jadx-gui "$@"'],
    }

    commands = [
        write(f"/usr/local/bin/{name}", *lines, mode="755")
        for name, lines in wrappers.items()
    ]
    commands += [
        "mkdir -p /usr/share/applications /root/Desktop",
        write(
            "/usr/share/applications/ghidra.desktop",
            "[Desktop Entry]",
            "Type=Application",
            "Name=Ghidra",
            "GenericName=Reverse Engineering Suite",
            "Comment=Decompile and analyze native binaries",
            "Exec=/usr/local/bin/ghidra %f",
            "Icon=application-x-executable",
            "Terminal=false",
            "Categories=Development;Utility;",
            "MimeType=application/x-executable;application/x-sharedlib;",
        ),
        write(
            "/usr/share/applications/jadx-gui.desktop",
            "[Desktop Entry]",
            "Type=Application",
            "Name=JADX",
            "GenericName=Dex to Java Decompiler",
            "Comment=Decompile APK and DEX files",
            "Exec=/usr/local/bin/jadx-gui %f",
            "Icon=applications-development",
            "Terminal=false",
            "Categories=Development;Utility;",
            "MimeType=application/java-archive;application/vnd.android.package-archive;",
        ),
        "install -m 755 /usr/share/applications/ghidra.desktop /root/Desktop/ghidra.desktop",
        "install -m 755 /usr/share/applications/jadx-gui.desktop /root/Desktop/jadx-gui.desktop",
        "update-desktop-database /usr/share/applications >/dev/null 2>&1 || true",
        write(
            "/etc/profile.d/devbox-forensics.sh",
            "# Forensic toolchain shortcuts. Login shells read this file directly;",
            "# /etc/bash.bashrc sources it for the XFCE terminal and tmux panes.",
            '[ -n "$DEVBOX_TOOLS_SOURCED" ] && return 0',
            "DEVBOX_TOOLS_SOURCED=1",
            "",
            "if [ -r /etc/profile.d/rea.sh ]; then",
            "  . /etc/profile.d/rea.sh",
            "fi",
            "",
            "alias ll='ls -alF'",
            "alias la='ls -A'",
            "alias vol3='vol'",
            "alias vol.py='vol'",
            "alias volshell3='volshell'",
            "alias pspy='pspy64'",
        ),
        "printf '%s\\n' '' '# DevBox forensic toolchain (non-login interactive shells)' "
        "'if [ -r /etc/profile.d/devbox-forensics.sh ]; then . /etc/profile.d/devbox-forensics.sh; fi' "
        ">> /etc/bash.bashrc",
    ]
    return commands


forensic_analysis_image = (
    _apt_install(
        _rdp_desktop_layer,
        "git", "gdb", "binwalk", "tshark", "wabt", "unzip", "binutils",
        *FORENSIC_APT_PACKAGES,
        *WORDPRESS_APT_PACKAGES,
    )
    .pip_install(*DOWNLOAD_PIP_PACKAGES, "volatility3", *FORENSIC_PIP_PACKAGES)
    .run_commands(
        f"curl -fsSL https://deb.nodesource.com/setup_{NODE_MAJOR_VERSION}.x | bash -",
        "apt-get install -y nodejs",
        f"npm install -g rea-agents@{REA_AGENTS_VERSION}",
        "mkdir -p /root/.config/opencode /root/.local/share/opencode /root/.cache/opencode",
        "curl -fsSL https://opencode.ai/install | bash",
        "ln -sf /root/.opencode/bin/opencode /usr/local/bin/opencode",
        "mkdir -p /opt/java",
        f"curl -fsSL -o /tmp/temurin21.tar.gz https://github.com/adoptium/temurin21-binaries/releases/download/jdk-{TEMURIN_JDK_VERSION.replace('+', '%2B')}/OpenJDK21U-jdk_x64_linux_hotspot_{TEMURIN_JDK_VERSION.split('+')[0]}_{TEMURIN_JDK_VERSION.split('+')[1]}.tar.gz",
        "tar -xzf /tmp/temurin21.tar.gz -C /opt/java",
        f"ln -sfn /opt/java/jdk-{TEMURIN_JDK_VERSION} /opt/java/temurin-21",
        "rm -f /tmp/temurin21.tar.gz",
        "mkdir -p /opt/ghidra",
        f"curl -fsSL -o /tmp/ghidra.zip https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_{GHIDRA_VERSION}_build/ghidra_{GHIDRA_VERSION}_PUBLIC_{GHIDRA_BUILD}.zip",
        "unzip -q /tmp/ghidra.zip -d /opt/ghidra",
        "rm -f /tmp/ghidra.zip",
        f"curl -fsSL -o /tmp/jadx.zip https://github.com/skylot/jadx/releases/download/v{JADX_VERSION}/jadx-{JADX_VERSION}.zip",
        "mkdir -p /opt/jadx && unzip -q /tmp/jadx.zip -d /opt/jadx && rm -f /tmp/jadx.zip",
        f"mkdir -p /opt/jadx-headless-mcp && curl -fsSL -o /opt/jadx-headless-mcp/jadx-headless-mcp-{JADX_HEADLESS_MCP_VERSION}-all.jar https://github.com/1013503897/jadx-headless-mcp/releases/download/v{JADX_HEADLESS_MCP_VERSION}/jadx-headless-mcp-{JADX_HEADLESS_MCP_VERSION}-all.jar",
        f"curl -fsSL -o /usr/local/bin/apktool.jar https://github.com/iBotPeaches/Apktool/releases/download/v{APKTOOL_VERSION}/apktool_{APKTOOL_VERSION}.jar",
        "printf '#!/bin/sh\\nexec java -jar /usr/local/bin/apktool.jar \"$@\"\\n' > /usr/local/bin/apktool && chmod +x /usr/local/bin/apktool",
        f"cat > /etc/profile.d/rea.sh << 'REA_EOF'\nexport JAVA_HOME=/opt/java/temurin-21\nexport GHIDRA_INSTALL_DIR=/opt/ghidra/ghidra_{GHIDRA_VERSION}_PUBLIC\nexport REA_GHIDRA_STARTUP_TIMEOUT_MS=120000\nexport REA_MCP_MAX_RESPONSE_BYTES=52428800\nexport REA_JADX_MCP_JAR=/opt/jadx-headless-mcp/jadx-headless-mcp-{JADX_HEADLESS_MCP_VERSION}-all.jar\nexport PATH=/opt/java/temurin-21/bin:$PATH\nREA_EOF",
         "chmod 644 /etc/profile.d/rea.sh",
         "bash -c 'source /etc/profile.d/rea.sh; rea setup --client opencode --yes'",
         *_forensic_shortcut_commands(),
         "mkdir -p /opt/forensic_analysis/volatility3/symbols",
         "curl -fsSL https://downloads.volatilityfoundation.org/volatility3/symbols/windows.zip -o /tmp/windows.zip",
         "curl -fsSL https://downloads.volatilityfoundation.org/volatility3/symbols/linux.zip -o /tmp/linux.zip",
         "curl -fsSL https://downloads.volatilityfoundation.org/volatility3/symbols/mac.zip -o /tmp/mac.zip",
         "unzip -q /tmp/windows.zip -d /opt/forensic_analysis/volatility3/symbols",
         "unzip -q /tmp/linux.zip -d /opt/forensic_analysis/volatility3/symbols",
         "unzip -q /tmp/mac.zip -d /opt/forensic_analysis/volatility3/symbols",
         "rm -f /tmp/windows.zip /tmp/linux.zip /tmp/mac.zip",
         f"curl -fsSL -o /usr/local/bin/pspy64 https://github.com/DominicBreuker/pspy/releases/download/{PSPY_VERSION}/pspy64",
         "echo 'c93f29a5cc1347bdb90e14a12424e6469c8cfea9a20b800bc249755f0043a3bb  /usr/local/bin/pspy64' | sha256sum -c -",
         "chmod +x /usr/local/bin/pspy64",
         # The gem is installed here; WORDPRESS_APT_PACKAGES only carries Ruby.
         f"gem install {' '.join(WORDPRESS_GEM_PACKAGES)} --version {WPSCAN_VERSION} --no-document --bindir /usr/local/bin",
         f"test -x /usr/local/bin/{WORDPRESS_GEM_PACKAGES[0]}",
         "printf %s IyEvdXNyL2Jpbi9lbnYgcHl0aG9uMwoiIiJJbi1ib3ggQ0xJIGFuZCBtZW51IGZvciBDVEYgY2hpbGQgYm94ZXMuCgpTdGRsaWIgb25seTogaXQgdGFsa3MgdG8gdGhlIGNvbnRyb2xsZXIgb3ZlciBIVFRQLCBzbyBpdCBydW5zIGJvdGggaW4gYQpGdW5jdGlvbiBib3ggYW5kIGluc2lkZSBhbiBIVEIgVk0gU2FuZGJveCB3aXRob3V0IE1vZGFsIGNyZWRlbnRpYWxzLgoiIiIKCmltcG9ydCBhcmdwYXJzZQppbXBvcnQganNvbgppbXBvcnQgb3MKaW1wb3J0IHN5cwppbXBvcnQgdXJsbGliLmVycm9yCmltcG9ydCB1cmxsaWIucGFyc2UKaW1wb3J0IHVybGxpYi5yZXF1ZXN0CgpFTlZfUEFUSCA9ICIvcnVuL2RldmJveC9jdGYuZW52IgoKCmRlZiBsb2FkX2VudihwYXRoPUVOVl9QQVRIKToKICAgICIiIlJlYWQgdGhlIGNvbnRyb2xsZXIgVVJML3Rva2VuIHdyaXR0ZW4gYXQgYm94IHN0YXJ0dXAuIiIiCiAgICB2YWx1ZXMgPSB7fQogICAgdHJ5OgogICAgICAgIHdpdGggb3BlbihwYXRoLCAiciIsIGVuY29kaW5nPSJ1dGYtOCIpIGFzIGhhbmRsZToKICAgICAgICAgICAgZm9yIGxpbmUgaW4gaGFuZGxlOgogICAgICAgICAgICAgICAga2V5LCBfLCB2YWx1ZSA9IGxpbmUucGFydGl0aW9uKCI9IikKICAgICAgICAgICAgICAgIHZhbHVlc1trZXkuc3RyaXAoKV0gPSB2YWx1ZS5zdHJpcCgpCiAgICBleGNlcHQgT1NFcnJvcjoKICAgICAgICBwYXNzCiAgICB2YWx1ZXNbIkNURl9DVExfVVJMIl0gPSBvcy5lbnZpcm9uLmdldCgiQ1RGX0NUTF9VUkwiLCB2YWx1ZXMuZ2V0KCJDVEZfQ1RMX1VSTCIsICIiKSkKICAgIHZhbHVlc1siQ1RGX0NUTF9UT0tFTiJdID0gb3MuZW52aXJvbi5nZXQoIkNURl9DVExfVE9LRU4iLCB2YWx1ZXMuZ2V0KCJDVEZfQ1RMX1RPS0VOIiwgIiIpKQogICAgdmFsdWVzWyJDVEZfUEFSRU5UX0lEIl0gPSBvcy5lbnZpcm9uLmdldCgiQ1RGX1BBUkVOVF9JRCIsIHZhbHVlcy5nZXQoIkNURl9QQVJFTlRfSUQiLCAiIikpCiAgICBpZiBub3QgdmFsdWVzWyJDVEZfQ1RMX1VSTCJdOgogICAgICAgIHJhaXNlIFN5c3RlbUV4aXQoIkNURiBjb250cm9sbGVyIGlzIG5vdCBydW5uaW5nIGluIHRoaXMgYm94IikKICAgIHJldHVybiB2YWx1ZXMKCgpkZWYgcmVxdWVzdChtZXRob2QsIHBhdGgsIGJvZHk9Tm9uZSwgKiwgZW52PU5vbmUpOgogICAgIiIiU2VuZCBvbmUgYXV0aGVudGljYXRlZCBKU09OIHJlcXVlc3QgdG8gdGhlIGNvbnRyb2xsZXIuIiIiCiAgICBlbnYgPSBlbnYgb3IgbG9hZF9lbnYoKQogICAgZGF0YSA9IGpzb24uZHVtcHMoYm9keSBvciB7fSkuZW5jb2RlKCkgaWYgYm9keSBpcyBub3QgTm9uZSBlbHNlIE5vbmUKICAgIHJlcSA9IHVybGxpYi5yZXF1ZXN0LlJlcXVlc3QoCiAgICAgICAgZW52WyJDVEZfQ1RMX1VSTCJdLnJzdHJpcCgiLyIpICsgcGF0aCwKICAgICAgICBkYXRhPWRhdGEsCiAgICAgICAgbWV0aG9kPW1ldGhvZCwKICAgICAgICBoZWFkZXJzPXsiWC1DVEYtVG9rZW4iOiBlbnZbIkNURl9DVExfVE9LRU4iXSwKICAgICAgICAgICAgICAgICAiQ29udGVudC1UeXBlIjogImFwcGxpY2F0aW9uL2pzb24ifSwKICAgICkKICAgIHRyeToKICAgICAgICB3aXRoIHVybGxpYi5yZXF1ZXN0LnVybG9wZW4ocmVxLCB0aW1lb3V0PTE4MCkgYXMgcmVzcG9uc2U6CiAgICAgICAgICAgIHJldHVybiBqc29uLmxvYWRzKHJlc3BvbnNlLnJlYWQoKS5kZWNvZGUoKSkKICAgIGV4Y2VwdCB1cmxsaWIuZXJyb3IuSFRUUEVycm9yIGFzIGVycm9yOgogICAgICAgIHRyeToKICAgICAgICAgICAgcGF5bG9hZCA9IGpzb24ubG9hZHMoZXJyb3IucmVhZCgpLmRlY29kZSgpKQogICAgICAgICAgICBtZXNzYWdlID0gcGF5bG9hZC5nZXQoImVycm9yIiwge30pLmdldCgibWVzc2FnZSIsIGVycm9yLnJlYXNvbikKICAgICAgICBleGNlcHQgRXhjZXB0aW9uOiAgIyBub3FhOiBCTEUwMDEgLSBhIHByb3h5IGVycm9yIGJvZHkgaXMgbm90IEpTT04KICAgICAgICAgICAgbWVzc2FnZSA9IHN0cihlcnJvci5yZWFzb24pCiAgICAgICAgcmFpc2UgU3lzdGVtRXhpdChmImNvbnRyb2xsZXIgZXJyb3IgKHtlcnJvci5jb2RlfSk6IHttZXNzYWdlfSIpCiAgICBleGNlcHQgdXJsbGliLmVycm9yLlVSTEVycm9yIGFzIGVycm9yOgogICAgICAgIHJhaXNlIFN5c3RlbUV4aXQoZiJjYW5ub3QgcmVhY2ggY29udHJvbGxlcjoge2Vycm9yLnJlYXNvbn0iKQoKCmRlZiBfZW1pdCh2YWx1ZSwgYXNfanNvbik6CiAgICBpZiBhc19qc29uOgogICAgICAgIHByaW50KGpzb24uZHVtcHModmFsdWUsIGluZGVudD0yKSkKICAgIGVsc2U6CiAgICAgICAgcHJpbnQodmFsdWUpCgoKZGVmIF9ib3hfbGluZXMocmVjb3JkKToKICAgIGxpbmVzID0gWwogICAgICAgIGYiICBpZDogICAgICAge3JlY29yZC5nZXQoJ2lkJyl9IiwKICAgICAgICBmIiAgbmFtZTogICAgIHtyZWNvcmQuZ2V0KCduYW1lJyl9IiwKICAgICAgICBmIiAgaW1hZ2U6ICAgIHtyZWNvcmQuZ2V0KCdraW5kJyl9ICh7cmVjb3JkLmdldCgncHJvZmlsZScpfSkiLAogICAgICAgIGYiICBzdGF0dXM6ICAge3JlY29yZC5nZXQoJ3N0YXR1cycpfSIsCiAgICAgICAgZiIgIHJlc291cmNlczp7cmVjb3JkLmdldCgnY3B1Jyl9IENQVSAvIHtyZWNvcmQuZ2V0KCdtZW1vcnknKX0gTWlCIgogICAgICAgICsgKGYiIC8ge3JlY29yZC5nZXQoJ2dwdScpfSIgaWYgcmVjb3JkLmdldCgiZ3B1IikgZWxzZSAiIiksCiAgICAgICAgZiIgIG5ldHdvcms6ICB7cmVjb3JkLmdldCgnbmV0d29yaycpfSAgdGFpbHNjYWxlPXtyZWNvcmQuZ2V0KCd0YWlsc2NhbGUnKX0iLAogICAgICAgIGYiICB0aW1lb3V0czogaGFyZD17cmVjb3JkLmdldCgndGltZW91dCcpfXMgaWRsZT17cmVjb3JkLmdldCgnaWRsZScpfXMiLAogICAgXQogICAgZm9yIG5hbWUsIHZhbHVlIGluIChyZWNvcmQuZ2V0KCJjb25uZWN0aW9ucyIpIG9yIHt9KS5pdGVtcygpOgogICAgICAgIGxpbmVzLmFwcGVuZChmIiAge25hbWU6PDl9IHt2YWx1ZX0iKQogICAgaWYgcmVjb3JkLmdldCgiZXJyb3IiKToKICAgICAgICBsaW5lcy5hcHBlbmQoZiIgIGVycm9yOiAgICB7cmVjb3JkWydlcnJvciddfSIpCiAgICByZXR1cm4gIlxuIi5qb2luKGxpbmVzKQoKCmRlZiBzcGF3bl9vcHRpb25zKGFyZ3MpOgogICAgIiIiQ0xJIGFyZ3VtZW50cyB0byB0aGUgb3B0aW9uIGRpY3QgYWNjZXB0ZWQgYnkgdGhlIGNvbnRyb2xsZXIuIiIiCiAgICBvcHRpb25zID0gewogICAgICAgICJraW5kIjogYXJncy5raW5kLAogICAgICAgICJwcm9maWxlIjogYXJncy5wcm9maWxlLAogICAgICAgICJuZXR3b3JrIjogYXJncy5uZXR3b3JrLAogICAgICAgICJ0YWlsc2NhbGUiOiBhcmdzLnRhaWxzY2FsZSwKICAgICAgICAidm9sdW1lIjogYXJncy52b2x1bWUsCiAgICAgICAgInBhY2thZ2VzIjogYXJncy5wYWNrYWdlLAogICAgfQogICAgZm9yIGtleSBpbiAoIm5hbWUiLCAiY3B1IiwgIm1lbW9yeSIsICJncHUiLCAidGltZW91dCIsICJpZGxlIik6CiAgICAgICAgdmFsdWUgPSBnZXRhdHRyKGFyZ3MsIGtleSwgTm9uZSkKICAgICAgICBpZiB2YWx1ZSBpcyBub3QgTm9uZToKICAgICAgICAgICAgb3B0aW9uc1trZXldID0gdmFsdWUKICAgIHJldHVybiBvcHRpb25zCgoKZGVmIGRvX3NwYXduKG9wdGlvbnMsICosIGFzX2pzb249RmFsc2UsIHllcz1GYWxzZSwgZHJ5X3J1bj1GYWxzZSwgZW52PU5vbmUpOgogICAgaWYgZHJ5X3J1bjoKICAgICAgICBwcmludChqc29uLmR1bXBzKG9wdGlvbnMsIGluZGVudD0yLCBzb3J0X2tleXM9VHJ1ZSkpCiAgICAgICAgcmV0dXJuCiAgICBpZiBub3QgYXNfanNvbiBhbmQgbm90IHllczoKICAgICAgICBwcmludCgiQWJvdXQgdG8gYWxsb2NhdGUgYSBjaGlsZCBib3g6IikKICAgICAgICBmb3Iga2V5LCB2YWx1ZSBpbiBzb3J0ZWQob3B0aW9ucy5pdGVtcygpKToKICAgICAgICAgICAgcHJpbnQoZiIgIHtrZXl9OiB7dmFsdWV9IikKICAgICAgICB0cnk6CiAgICAgICAgICAgIGFuc3dlciA9IGlucHV0KCJQcm9jZWVkPyBbeS9OXSAiKQogICAgICAgIGV4Y2VwdCBFT0ZFcnJvcjoKICAgICAgICAgICAgYW5zd2VyID0gIiIKICAgICAgICBpZiBhbnN3ZXIuc3RyaXAoKS5sb3dlcigpIG5vdCBpbiAoInkiLCAieWVzIik6CiAgICAgICAgICAgIHByaW50KCJDYW5jZWxsZWQuIikKICAgICAgICAgICAgcmV0dXJuCiAgICBwYXlsb2FkID0gcmVxdWVzdCgiUE9TVCIsICIvc3Bhd24iLCBvcHRpb25zLCBlbnY9ZW52KVsiYm94Il0KICAgIF9lbWl0KF9ib3hfbGluZXMocGF5bG9hZCkgaWYgbm90IGFzX2pzb24gZWxzZSBwYXlsb2FkLCBhc19qc29uKQoKCmRlZiBjbWRfc3Bhd24oYXJncyk6CiAgICBkb19zcGF3bihzcGF3bl9vcHRpb25zKGFyZ3MpLCBhc19qc29uPWFyZ3MuanNvbiwgeWVzPWFyZ3MueWVzLCBkcnlfcnVuPWFyZ3MuZHJ5X3J1bikKCgpkZWYgY21kX2xpc3QoYXJncyk6CiAgICBib3hlcyA9IHJlcXVlc3QoIkdFVCIsICIvbGlzdCIpWyJib3hlcyJdCiAgICBpZiBhcmdzLmpzb246CiAgICAgICAgcHJpbnQoanNvbi5kdW1wcyhib3hlcywgaW5kZW50PTIpKQogICAgICAgIHJldHVybgogICAgaWYgbm90IGJveGVzOgogICAgICAgIHByaW50KCJObyBjaGlsZCBib3hlcy4iKQogICAgICAgIHJldHVybgogICAgcHJpbnQoZiJ7J0lEJzo8MTh9IHsnTkFNRSc6PDIwfSB7J0lNQUdFJzo8MTJ9IHsnU1RBVFVTJzo8MTB9IHsnQUdFJzo+N30iKQogICAgbm93ID0gX19pbXBvcnRfXygidGltZSIpLnRpbWUoKQogICAgZm9yIGJveCBpbiBib3hlczoKICAgICAgICBhZ2UgPSBpbnQobm93IC0gYm94LmdldCgiY3JlYXRlZF9hdCIsIG5vdykpCiAgICAgICAgcHJpbnQoZiJ7Ym94LmdldCgnaWQnLCAnJyk6PDE4fSB7Ym94LmdldCgnbmFtZScsICcnKTo8MjB9ICIKICAgICAgICAgICAgICBmIntib3guZ2V0KCdraW5kJywgJycpOjwxMn0ge2JveC5nZXQoJ3N0YXR1cycsICcnKTo8MTB9IHthZ2U6PjZ9cyIpCgoKZGVmIGNtZF9pbmZvKGFyZ3MpOgogICAgYm94ID0gcmVxdWVzdCgiR0VUIiwgIi9pbmZvPyIgKyB1cmxsaWIucGFyc2UudXJsZW5jb2RlKHsiaWQiOiBhcmdzLmlkfSkpWyJib3giXQogICAgX2VtaXQoX2JveF9saW5lcyhib3gpIGlmIG5vdCBhcmdzLmpzb24gZWxzZSBib3gsIGFyZ3MuanNvbikKCgpkZWYgY21kX25ldChhcmdzKToKICAgIGRldGFpbHMgPSByZXF1ZXN0KCJHRVQiLCAiL25ldD8iICsgdXJsbGliLnBhcnNlLnVybGVuY29kZSh7ImlkIjogYXJncy5pZH0pKVsibmV0Il0KICAgIGlmIGFyZ3MuanNvbjoKICAgICAgICBwcmludChqc29uLmR1bXBzKGRldGFpbHMsIGluZGVudD0yKSkKICAgICAgICByZXR1cm4KICAgIGZvciBuYW1lLCB2YWx1ZSBpbiBkZXRhaWxzLml0ZW1zKCk6CiAgICAgICAgcHJpbnQoZiJcbj09IHtuYW1lfSA9PVxue3ZhbHVlfSIpCgoKZGVmIGNtZF9zdG9wKGFyZ3MpOgogICAgYm94ID0gcmVxdWVzdCgiUE9TVCIsICIvc3RvcCIsIHsiaWQiOiBhcmdzLmlkfSlbImJveCJdCiAgICBwcmludChmIlN0b3BwZWQge2JveFsnaWQnXX0gKHtib3hbJ3N0YXR1cyddfSkiKQoKCmRlZiBjbWRfZXhlYyhhcmdzKToKICAgIHJlc3VsdCA9IHJlcXVlc3QoIlBPU1QiLCAiL2V4ZWMiLCB7ImlkIjogYXJncy5pZCwgImFyZ3YiOiBhcmdzLmNvbW1hbmR9KVsicmVzdWx0Il0KICAgIGlmIHJlc3VsdC5nZXQoInN0ZG91dCIpOgogICAgICAgIHByaW50KHJlc3VsdFsic3Rkb3V0Il0sIGVuZD0iIikKICAgIGlmIHJlc3VsdC5nZXQoInN0ZGVyciIpOgogICAgICAgIHByaW50KHJlc3VsdFsic3RkZXJyIl0sIGVuZD0iIiwgZmlsZT1zeXMuc3RkZXJyKQogICAgcmV0dXJuIGludChyZXN1bHQuZ2V0KCJleGl0X2NvZGUiKSBvciAwKQoKCmRlZiBjbWRfaGVhbHRoKGFyZ3MpOgogICAgX2VtaXQocmVxdWVzdCgiR0VUIiwgIi9oZWFsdGgiKSwgYXJncy5qc29uKQoKCmRlZiBjbWRfbWVudShhcmdzKToKICAgICIiIlByb21wdC1kcml2ZW4gd3JhcHBlciBhcm91bmQgc3Bhd24uIiIiCiAgICBkZWYgYXNrKGxhYmVsLCBkZWZhdWx0KToKICAgICAgICB2YWx1ZSA9IGlucHV0KGYie2xhYmVsfSBbe2RlZmF1bHR9XTogIikuc3RyaXAoKQogICAgICAgIHJldHVybiB2YWx1ZSBvciBkZWZhdWx0CgogICAgcHJpbnQoIkNURiBjaGlsZCBib3giKQogICAga2luZCA9IGFzaygiaW1hZ2UgKHRvb2xib3gvc3RhbmRhcmQvZm9yZW5zaWNzL3JkcCkiLCAidG9vbGJveCIpCiAgICBwcm9maWxlID0gYXNrKCJwcm9maWxlIChzbWFsbC9tZWRpdW0vbGFyZ2UvZ3B1LXQ0KSIsICJzbWFsbCIpCiAgICBuZXR3b3JrID0gYXNrKCJuZXR3b3JrIChub25lL2xhYnMvc3RhcnRpbmctcG9pbnQvYm90aCkiLCAiYm90aCIpCiAgICBuYW1lID0gYXNrKCJuYW1lIChibGFuayA9IGdlbmVyYXRlZCkiLCAiIikKICAgIHRhaWxzY2FsZSA9IGFzaygidGFpbHNjYWxlIChhdXRvL29uL29mZikiLCAiYXV0byIpCiAgICBwYWNrYWdlcyA9IGFzaygiZXh0cmEgYXB0IHBhY2thZ2VzIChzcGFjZSBzZXBhcmF0ZWQpIiwgIiIpCiAgICBvcHRpb25zID0gewogICAgICAgICJraW5kIjoga2luZCwgInByb2ZpbGUiOiBwcm9maWxlLCAibmV0d29yayI6IG5ldHdvcmssCiAgICAgICAgInRhaWxzY2FsZSI6IHRhaWxzY2FsZSwgInZvbHVtZSI6IFRydWUsCiAgICAgICAgInBhY2thZ2VzIjogcGFja2FnZXMuc3BsaXQoKSwKICAgIH0KICAgIGlmIG5hbWU6CiAgICAgICAgb3B0aW9uc1sibmFtZSJdID0gbmFtZQogICAgZG9fc3Bhd24ob3B0aW9ucykKCgpkZWYgYnVpbGRfcGFyc2VyKCk6CiAgICBwYXJzZXIgPSBhcmdwYXJzZS5Bcmd1bWVudFBhcnNlcihwcm9nPSJkZXZib3gtY3RsIiwgZGVzY3JpcHRpb249Ik1hbmFnZSBDVEYgY2hpbGQgYm94ZXMiKQogICAgc3ViID0gcGFyc2VyLmFkZF9zdWJwYXJzZXJzKGRlc3Q9ImNvbW1hbmQiLCByZXF1aXJlZD1UcnVlKQoKICAgIHNwYXduID0gc3ViLmFkZF9wYXJzZXIoInNwYXduIiwgaGVscD0iYWxsb2NhdGUgYSBjaGlsZCBib3giKQogICAgc3Bhd24uYWRkX2FyZ3VtZW50KCItLWtpbmQiLCBkZWZhdWx0PSJ0b29sYm94IiwKICAgICAgICAgICAgICAgICAgICAgICBjaG9pY2VzPVsidG9vbGJveCIsICJzdGFuZGFyZCIsICJmb3JlbnNpY3MiLCAicmRwIl0pCiAgICBzcGF3bi5hZGRfYXJndW1lbnQoIi0tcHJvZmlsZSIsIGRlZmF1bHQ9InNtYWxsIiwKICAgICAgICAgICAgICAgICAgICAgICBjaG9pY2VzPVsic21hbGwiLCAibWVkaXVtIiwgImxhcmdlIiwgImdwdS10NCJdKQogICAgc3Bhd24uYWRkX2FyZ3VtZW50KCItLW5ldHdvcmsiLCBkZWZhdWx0PSJib3RoIiwKICAgICAgICAgICAgICAgICAgICAgICBjaG9pY2VzPVsibm9uZSIsICJsYWJzIiwgInN0YXJ0aW5nLXBvaW50IiwgImJvdGgiXSkKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS10YWlsc2NhbGUiLCBkZWZhdWx0PSJhdXRvIiwgY2hvaWNlcz1bImF1dG8iLCAib24iLCAib2ZmIl0pCiAgICBzcGF3bi5hZGRfYXJndW1lbnQoIi0tbmFtZSIsIGRlZmF1bHQ9Tm9uZSkKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS1wYWNrYWdlIiwgYWN0aW9uPSJhcHBlbmQiLCBkZWZhdWx0PVtdKQogICAgc3Bhd24uYWRkX2FyZ3VtZW50KCItLWNwdSIsIHR5cGU9ZmxvYXQsIGRlZmF1bHQ9Tm9uZSkKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS1tZW1vcnkiLCB0eXBlPWludCwgZGVmYXVsdD1Ob25lKQogICAgc3Bhd24uYWRkX2FyZ3VtZW50KCItLWdwdSIsIGRlZmF1bHQ9Tm9uZSkKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS10aW1lb3V0IiwgdHlwZT1pbnQsIGRlZmF1bHQ9Tm9uZSkKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS1pZGxlIiwgdHlwZT1pbnQsIGRlZmF1bHQ9Tm9uZSkKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS1uby12b2x1bWUiLCBkZXN0PSJ2b2x1bWUiLCBhY3Rpb249InN0b3JlX2ZhbHNlIiwgZGVmYXVsdD1UcnVlKQogICAgc3Bhd24uYWRkX2FyZ3VtZW50KCItLXllcyIsIGFjdGlvbj0ic3RvcmVfdHJ1ZSIpCiAgICBzcGF3bi5hZGRfYXJndW1lbnQoIi0tZHJ5LXJ1biIsIGFjdGlvbj0ic3RvcmVfdHJ1ZSIpCiAgICBzcGF3bi5hZGRfYXJndW1lbnQoIi0tanNvbiIsIGFjdGlvbj0ic3RvcmVfdHJ1ZSIpCiAgICBzcGF3bi5zZXRfZGVmYXVsdHMoZnVuYz1jbWRfc3Bhd24pCgogICAgbGlzdGluZyA9IHN1Yi5hZGRfcGFyc2VyKCJsaXN0IiwgaGVscD0ibGlzdCB0aGlzIHBhcmVudCdzIGNoaWxkcmVuIikKICAgIGxpc3RpbmcuYWRkX2FyZ3VtZW50KCItLWpzb24iLCBhY3Rpb249InN0b3JlX3RydWUiKQogICAgbGlzdGluZy5zZXRfZGVmYXVsdHMoZnVuYz1jbWRfbGlzdCkKCiAgICBpbmZvID0gc3ViLmFkZF9wYXJzZXIoImluZm8iLCBoZWxwPSJzaG93IG9uZSBjaGlsZCIpCiAgICBpbmZvLmFkZF9hcmd1bWVudCgiaWQiKQogICAgaW5mby5hZGRfYXJndW1lbnQoIi0tanNvbiIsIGFjdGlvbj0ic3RvcmVfdHJ1ZSIpCiAgICBpbmZvLnNldF9kZWZhdWx0cyhmdW5jPWNtZF9pbmZvKQoKICAgIG5ldCA9IHN1Yi5hZGRfcGFyc2VyKCJuZXQiLCBoZWxwPSJzaG93IGEgY2hpbGQncyBuZXR3b3JrIGRldGFpbHMiKQogICAgbmV0LmFkZF9hcmd1bWVudCgiaWQiKQogICAgbmV0LmFkZF9hcmd1bWVudCgiLS1qc29uIiwgYWN0aW9uPSJzdG9yZV90cnVlIikKICAgIG5ldC5zZXRfZGVmYXVsdHMoZnVuYz1jbWRfbmV0KQoKICAgIHN0b3AgPSBzdWIuYWRkX3BhcnNlcigic3RvcCIsIGhlbHA9InRlcm1pbmF0ZSBhIGNoaWxkIikKICAgIHN0b3AuYWRkX2FyZ3VtZW50KCJpZCIpCiAgICBzdG9wLnNldF9kZWZhdWx0cyhmdW5jPWNtZF9zdG9wKQoKICAgIGV4ZWN1dGUgPSBzdWIuYWRkX3BhcnNlcigiZXhlYyIsIGhlbHA9InJ1biBhIGNvbW1hbmQgaW4gYSBjaGlsZCIpCiAgICBleGVjdXRlLmFkZF9hcmd1bWVudCgiaWQiKQogICAgZXhlY3V0ZS5hZGRfYXJndW1lbnQoImNvbW1hbmQiLCBuYXJncz1hcmdwYXJzZS5SRU1BSU5ERVIpCiAgICBleGVjdXRlLnNldF9kZWZhdWx0cyhmdW5jPWNtZF9leGVjKQoKICAgIGhlYWx0aCA9IHN1Yi5hZGRfcGFyc2VyKCJoZWFsdGgiLCBoZWxwPSJjaGVjayB0aGUgY29udHJvbGxlciIpCiAgICBoZWFsdGguYWRkX2FyZ3VtZW50KCItLWpzb24iLCBhY3Rpb249InN0b3JlX3RydWUiKQogICAgaGVhbHRoLnNldF9kZWZhdWx0cyhmdW5jPWNtZF9oZWFsdGgpCgogICAgbWVudSA9IHN1Yi5hZGRfcGFyc2VyKCJtZW51IiwgaGVscD0iaW50ZXJhY3RpdmUgc3Bhd24gd2l6YXJkIikKICAgIG1lbnUuc2V0X2RlZmF1bHRzKGZ1bmM9Y21kX21lbnUpCiAgICByZXR1cm4gcGFyc2VyCgoKZGVmIG1haW4oYXJndj1Ob25lKToKICAgIGFyZ3MgPSBidWlsZF9wYXJzZXIoKS5wYXJzZV9hcmdzKGFyZ3YpCiAgICByZXR1cm4gYXJncy5mdW5jKGFyZ3MpCgoKaWYgX19uYW1lX18gPT0gIl9fbWFpbl9fIjoKICAgIHN5cy5leGl0KG1haW4oKSBvciAwKQo= | base64 -d > /usr/local/bin/devbox-ctl",
         "chmod 755 /usr/local/bin/devbox-ctl",
         *get_ssh_setup_commands()
    )
    # Unique step so a changed source tree cannot be served by a stale image.
    .run_commands("printf '%s\\n' ctf-image-v2 > /etc/devbox-ctf-version")
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "tmux.conf"), "/etc/devbox/tmux.conf", copy=True)
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "ui", "quotes.json"), "/etc/quotes.json", copy=True)
    .add_local_python_source(
        "devbox_core.images", "runtime.shared_runtime", "runtime.utils", "devbox_core.config",
        "runtime.persistence_utils", "runtime.backup_utils", "runtime.cost_tracker", "runtime.htb_vm", "ui.quotes_loader",
        "runtime.tailscale_runtime", "runtime.rdp_quality", "devbox_core.box_identity",
        "runtime.ctf_boxes", "runtime.ctf_controller", "runtime.ctf_ctl",
        copy=True,
    )
    # Children are created from image objects at runtime inside this Function,
    # so every local path those image definitions reference must exist here.
    .add_local_dir(os.path.join(_IMAGES_DIR, "..", "integrations"), "/root/integrations", copy=True)
    .add_local_dir(os.path.join(_IMAGES_DIR, "..", "ui"), "/root/ui", copy=True)
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "opencode.json"), "/etc/devbox/opencode.json")
)

llm_playroom_image = (
    _apt_install(
        create_base_minimal_image(),
        "pciutils",
        "lshw",
        "zstd",
    )
    .run_commands(
        # Install Ollama
        "curl -fsSL https://ollama.com/install.sh | bash",
        *get_ssh_setup_commands()
    )
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "tmux.conf"), "/etc/devbox/tmux.conf", copy=True)
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "ui", "quotes.json"), "/etc/quotes.json", copy=True)
    .add_local_python_source(
        "devbox_core.images", "runtime.shared_runtime", "runtime.utils", "devbox_core.config",
        "runtime.persistence_utils", "runtime.backup_utils", "runtime.cost_tracker", "runtime.htb_vm", "ui.quotes_loader",
        "runtime.tailscale_runtime", "runtime.rdp_quality", "devbox_core.box_identity",
        copy=True,
    )
)

llamacpp_cpu_image = (
    _apt_install(
        create_base_minimal_image(),
        "libssl3",
        "libcurl4",
        "zlib1g",
    )
    .pip_install(
        "exa-py",
        "openai",
        "httpx",
        "hf",
        "huggingface_hub",
        "hf_transfer",
    )
    .run_commands(
        # Download and extract prebuilt llama.cpp binaries
        f"curl -L -o /tmp/llama.tar.gz https://github.com/ggml-org/llama.cpp/releases/download/{LLAMACPP_VERSION}/llama-{LLAMACPP_VERSION}-bin-ubuntu-x64.tar.gz",
        "mkdir -p /opt/llama.cpp",
        "tar -xzf /tmp/llama.tar.gz -C /opt/llama.cpp --strip-components=1",
        "rm /tmp/llama.tar.gz",

        # symlinks for easy access
        "ln -sf /opt/llama.cpp/llama-cli /usr/local/bin/llama-cli",
        "ln -sf /opt/llama.cpp/llama-server /usr/local/bin/llama-server",
        "ln -sf /opt/llama.cpp/llama-bench /usr/local/bin/llama-bench",
        "ln -sf /opt/llama.cpp/llama-mtmd-cli /usr/local/bin/llama-mtmd-cli",

        *get_ssh_setup_commands()
    )
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "tmux.conf"), "/etc/devbox/tmux.conf", copy=True)
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "ui", "quotes.json"), "/etc/quotes.json", copy=True)
    .add_local_python_source(
        "devbox_core.images", "runtime.shared_runtime", "runtime.utils", "devbox_core.config",
        "runtime.persistence_utils", "runtime.backup_utils", "runtime.cost_tracker", "integrations.exa_helper", "integrations.exa_proxy", "ui.quotes_loader",
        "runtime.llamacpp_runtime", "devbox_core.llamacpp_models",
        "runtime.tailscale_runtime", "runtime.rdp_quality", "devbox_core.box_identity",
        copy=True,
    )
)

rdp_devbox_image = (
    _rdp_desktop_layer
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "integrations", "tmux.conf"), "/etc/devbox/tmux.conf", copy=True)
    .add_local_file(os.path.join(_IMAGES_DIR, "..", "ui", "quotes.json"), "/etc/quotes.json", copy=True)
    .add_local_python_source(
        "devbox_core.images", "runtime.shared_runtime", "runtime.utils", "devbox_core.config",
        "runtime.persistence_utils", "runtime.backup_utils", "runtime.cost_tracker", "runtime.htb_vm", "ui.quotes_loader",
        "runtime.tailscale_runtime", "runtime.rdp_quality", "devbox_core.box_identity",
        copy=True,
    )
)
