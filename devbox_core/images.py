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
         "printf '%s\\n' '#!/bin/sh' 'PYTHONPATH=/root exec python3 -m runtime.ctf_ctl \"$@\"' > /usr/local/bin/devbox-ctl",
         "chmod 755 /usr/local/bin/devbox-ctl",
         "mkdir -p /root/runtime",
         "printf %s IiIiSW4tYm94IENMSSBhbmQgbWVudSBmb3IgQ1RGIGNoaWxkIGJveGVzLgoKU3RkbGliIG9ubHk6IGl0IHRhbGtzIHRvIHRoZSBjb250cm9sbGVyIG92ZXIgSFRUUCwgc28gaXQgcnVucyBib3RoIGluIGEKRnVuY3Rpb24gYm94IGFuZCBpbnNpZGUgYW4gSFRCIFZNIFNhbmRib3ggd2l0aG91dCBNb2RhbCBjcmVkZW50aWFscy4KIiIiCgppbXBvcnQgYXJncGFyc2UKaW1wb3J0IGpzb24KaW1wb3J0IG9zCmltcG9ydCBzeXMKaW1wb3J0IHVybGxpYi5lcnJvcgppbXBvcnQgdXJsbGliLnBhcnNlCmltcG9ydCB1cmxsaWIucmVxdWVzdAoKRU5WX1BBVEggPSAiL3J1bi9kZXZib3gvY3RmLmVudiIKCgpkZWYgbG9hZF9lbnYocGF0aD1FTlZfUEFUSCk6CiAgICAiIiJSZWFkIHRoZSBjb250cm9sbGVyIFVSTC90b2tlbiB3cml0dGVuIGF0IGJveCBzdGFydHVwLiIiIgogICAgdmFsdWVzID0ge30KICAgIHRyeToKICAgICAgICB3aXRoIG9wZW4ocGF0aCwgInIiLCBlbmNvZGluZz0idXRmLTgiKSBhcyBoYW5kbGU6CiAgICAgICAgICAgIGZvciBsaW5lIGluIGhhbmRsZToKICAgICAgICAgICAgICAgIGtleSwgXywgdmFsdWUgPSBsaW5lLnBhcnRpdGlvbigiPSIpCiAgICAgICAgICAgICAgICB2YWx1ZXNba2V5LnN0cmlwKCldID0gdmFsdWUuc3RyaXAoKQogICAgZXhjZXB0IE9TRXJyb3I6CiAgICAgICAgcGFzcwogICAgdmFsdWVzWyJDVEZfQ1RMX1VSTCJdID0gb3MuZW52aXJvbi5nZXQoIkNURl9DVExfVVJMIiwgdmFsdWVzLmdldCgiQ1RGX0NUTF9VUkwiLCAiIikpCiAgICB2YWx1ZXNbIkNURl9DVExfVE9LRU4iXSA9IG9zLmVudmlyb24uZ2V0KCJDVEZfQ1RMX1RPS0VOIiwgdmFsdWVzLmdldCgiQ1RGX0NUTF9UT0tFTiIsICIiKSkKICAgIHZhbHVlc1siQ1RGX1BBUkVOVF9JRCJdID0gb3MuZW52aXJvbi5nZXQoIkNURl9QQVJFTlRfSUQiLCB2YWx1ZXMuZ2V0KCJDVEZfUEFSRU5UX0lEIiwgIiIpKQogICAgaWYgbm90IHZhbHVlc1siQ1RGX0NUTF9VUkwiXToKICAgICAgICByYWlzZSBTeXN0ZW1FeGl0KCJDVEYgY29udHJvbGxlciBpcyBub3QgcnVubmluZyBpbiB0aGlzIGJveCIpCiAgICByZXR1cm4gdmFsdWVzCgoKZGVmIHJlcXVlc3QobWV0aG9kLCBwYXRoLCBib2R5PU5vbmUsICosIGVudj1Ob25lKToKICAgICIiIlNlbmQgb25lIGF1dGhlbnRpY2F0ZWQgSlNPTiByZXF1ZXN0IHRvIHRoZSBjb250cm9sbGVyLiIiIgogICAgZW52ID0gZW52IG9yIGxvYWRfZW52KCkKICAgIGRhdGEgPSBqc29uLmR1bXBzKGJvZHkgb3Ige30pLmVuY29kZSgpIGlmIGJvZHkgaXMgbm90IE5vbmUgZWxzZSBOb25lCiAgICByZXEgPSB1cmxsaWIucmVxdWVzdC5SZXF1ZXN0KAogICAgICAgIGVudlsiQ1RGX0NUTF9VUkwiXS5yc3RyaXAoIi8iKSArIHBhdGgsCiAgICAgICAgZGF0YT1kYXRhLAogICAgICAgIG1ldGhvZD1tZXRob2QsCiAgICAgICAgaGVhZGVycz17IlgtQ1RGLVRva2VuIjogZW52WyJDVEZfQ1RMX1RPS0VOIl0sCiAgICAgICAgICAgICAgICAgIkNvbnRlbnQtVHlwZSI6ICJhcHBsaWNhdGlvbi9qc29uIn0sCiAgICApCiAgICB0cnk6CiAgICAgICAgd2l0aCB1cmxsaWIucmVxdWVzdC51cmxvcGVuKHJlcSwgdGltZW91dD0xODApIGFzIHJlc3BvbnNlOgogICAgICAgICAgICByZXR1cm4ganNvbi5sb2FkcyhyZXNwb25zZS5yZWFkKCkuZGVjb2RlKCkpCiAgICBleGNlcHQgdXJsbGliLmVycm9yLkhUVFBFcnJvciBhcyBlcnJvcjoKICAgICAgICB0cnk6CiAgICAgICAgICAgIHBheWxvYWQgPSBqc29uLmxvYWRzKGVycm9yLnJlYWQoKS5kZWNvZGUoKSkKICAgICAgICAgICAgbWVzc2FnZSA9IHBheWxvYWQuZ2V0KCJlcnJvciIsIHt9KS5nZXQoIm1lc3NhZ2UiLCBlcnJvci5yZWFzb24pCiAgICAgICAgZXhjZXB0IEV4Y2VwdGlvbjogICMgbm9xYTogQkxFMDAxIC0gYSBwcm94eSBlcnJvciBib2R5IGlzIG5vdCBKU09OCiAgICAgICAgICAgIG1lc3NhZ2UgPSBzdHIoZXJyb3IucmVhc29uKQogICAgICAgIHJhaXNlIFN5c3RlbUV4aXQoZiJjb250cm9sbGVyIGVycm9yICh7ZXJyb3IuY29kZX0pOiB7bWVzc2FnZX0iKQogICAgZXhjZXB0IHVybGxpYi5lcnJvci5VUkxFcnJvciBhcyBlcnJvcjoKICAgICAgICByYWlzZSBTeXN0ZW1FeGl0KGYiY2Fubm90IHJlYWNoIGNvbnRyb2xsZXI6IHtlcnJvci5yZWFzb259IikKCgpkZWYgX2VtaXQodmFsdWUsIGFzX2pzb24pOgogICAgaWYgYXNfanNvbjoKICAgICAgICBwcmludChqc29uLmR1bXBzKHZhbHVlLCBpbmRlbnQ9MikpCiAgICBlbHNlOgogICAgICAgIHByaW50KHZhbHVlKQoKCmRlZiBfYm94X2xpbmVzKHJlY29yZCk6CiAgICBsaW5lcyA9IFsKICAgICAgICBmIiAgaWQ6ICAgICAgIHtyZWNvcmQuZ2V0KCdpZCcpfSIsCiAgICAgICAgZiIgIG5hbWU6ICAgICB7cmVjb3JkLmdldCgnbmFtZScpfSIsCiAgICAgICAgZiIgIGltYWdlOiAgICB7cmVjb3JkLmdldCgna2luZCcpfSAoe3JlY29yZC5nZXQoJ3Byb2ZpbGUnKX0pIiwKICAgICAgICBmIiAgc3RhdHVzOiAgIHtyZWNvcmQuZ2V0KCdzdGF0dXMnKX0iLAogICAgICAgIGYiICByZXNvdXJjZXM6e3JlY29yZC5nZXQoJ2NwdScpfSBDUFUgLyB7cmVjb3JkLmdldCgnbWVtb3J5Jyl9IE1pQiIKICAgICAgICArIChmIiAvIHtyZWNvcmQuZ2V0KCdncHUnKX0iIGlmIHJlY29yZC5nZXQoImdwdSIpIGVsc2UgIiIpLAogICAgICAgIGYiICBuZXR3b3JrOiAge3JlY29yZC5nZXQoJ25ldHdvcmsnKX0gIHRhaWxzY2FsZT17cmVjb3JkLmdldCgndGFpbHNjYWxlJyl9IiwKICAgICAgICBmIiAgdGltZW91dHM6IGhhcmQ9e3JlY29yZC5nZXQoJ3RpbWVvdXQnKX1zIGlkbGU9e3JlY29yZC5nZXQoJ2lkbGUnKX1zIiwKICAgIF0KICAgIGZvciBuYW1lLCB2YWx1ZSBpbiAocmVjb3JkLmdldCgiY29ubmVjdGlvbnMiKSBvciB7fSkuaXRlbXMoKToKICAgICAgICBsaW5lcy5hcHBlbmQoZiIgIHtuYW1lOjw5fSB7dmFsdWV9IikKICAgIGlmIHJlY29yZC5nZXQoImVycm9yIik6CiAgICAgICAgbGluZXMuYXBwZW5kKGYiICBlcnJvcjogICAge3JlY29yZFsnZXJyb3InXX0iKQogICAgcmV0dXJuICJcbiIuam9pbihsaW5lcykKCgpkZWYgc3Bhd25fb3B0aW9ucyhhcmdzKToKICAgICIiIkNMSSBhcmd1bWVudHMgdG8gdGhlIG9wdGlvbiBkaWN0IGFjY2VwdGVkIGJ5IHRoZSBjb250cm9sbGVyLiIiIgogICAgb3B0aW9ucyA9IHsKICAgICAgICAia2luZCI6IGFyZ3Mua2luZCwKICAgICAgICAicHJvZmlsZSI6IGFyZ3MucHJvZmlsZSwKICAgICAgICAibmV0d29yayI6IGFyZ3MubmV0d29yaywKICAgICAgICAidGFpbHNjYWxlIjogYXJncy50YWlsc2NhbGUsCiAgICAgICAgInZvbHVtZSI6IGFyZ3Mudm9sdW1lLAogICAgICAgICJwYWNrYWdlcyI6IGFyZ3MucGFja2FnZSwKICAgIH0KICAgIGZvciBrZXkgaW4gKCJuYW1lIiwgImNwdSIsICJtZW1vcnkiLCAiZ3B1IiwgInRpbWVvdXQiLCAiaWRsZSIpOgogICAgICAgIHZhbHVlID0gZ2V0YXR0cihhcmdzLCBrZXksIE5vbmUpCiAgICAgICAgaWYgdmFsdWUgaXMgbm90IE5vbmU6CiAgICAgICAgICAgIG9wdGlvbnNba2V5XSA9IHZhbHVlCiAgICByZXR1cm4gb3B0aW9ucwoKCmRlZiBkb19zcGF3bihvcHRpb25zLCAqLCBhc19qc29uPUZhbHNlLCB5ZXM9RmFsc2UsIGRyeV9ydW49RmFsc2UsIGVudj1Ob25lKToKICAgIGlmIGRyeV9ydW46CiAgICAgICAgcHJpbnQoanNvbi5kdW1wcyhvcHRpb25zLCBpbmRlbnQ9Miwgc29ydF9rZXlzPVRydWUpKQogICAgICAgIHJldHVybgogICAgaWYgbm90IGFzX2pzb24gYW5kIG5vdCB5ZXM6CiAgICAgICAgcHJpbnQoIkFib3V0IHRvIGFsbG9jYXRlIGEgY2hpbGQgYm94OiIpCiAgICAgICAgZm9yIGtleSwgdmFsdWUgaW4gc29ydGVkKG9wdGlvbnMuaXRlbXMoKSk6CiAgICAgICAgICAgIHByaW50KGYiICB7a2V5fToge3ZhbHVlfSIpCiAgICAgICAgdHJ5OgogICAgICAgICAgICBhbnN3ZXIgPSBpbnB1dCgiUHJvY2VlZD8gW3kvTl0gIikKICAgICAgICBleGNlcHQgRU9GRXJyb3I6CiAgICAgICAgICAgIGFuc3dlciA9ICIiCiAgICAgICAgaWYgYW5zd2VyLnN0cmlwKCkubG93ZXIoKSBub3QgaW4gKCJ5IiwgInllcyIpOgogICAgICAgICAgICBwcmludCgiQ2FuY2VsbGVkLiIpCiAgICAgICAgICAgIHJldHVybgogICAgcGF5bG9hZCA9IHJlcXVlc3QoIlBPU1QiLCAiL3NwYXduIiwgb3B0aW9ucywgZW52PWVudilbImJveCJdCiAgICBfZW1pdChfYm94X2xpbmVzKHBheWxvYWQpIGlmIG5vdCBhc19qc29uIGVsc2UgcGF5bG9hZCwgYXNfanNvbikKCgpkZWYgY21kX3NwYXduKGFyZ3MpOgogICAgZG9fc3Bhd24oc3Bhd25fb3B0aW9ucyhhcmdzKSwgYXNfanNvbj1hcmdzLmpzb24sIHllcz1hcmdzLnllcywgZHJ5X3J1bj1hcmdzLmRyeV9ydW4pCgoKZGVmIGNtZF9saXN0KGFyZ3MpOgogICAgYm94ZXMgPSByZXF1ZXN0KCJHRVQiLCAiL2xpc3QiKVsiYm94ZXMiXQogICAgaWYgYXJncy5qc29uOgogICAgICAgIHByaW50KGpzb24uZHVtcHMoYm94ZXMsIGluZGVudD0yKSkKICAgICAgICByZXR1cm4KICAgIGlmIG5vdCBib3hlczoKICAgICAgICBwcmludCgiTm8gY2hpbGQgYm94ZXMuIikKICAgICAgICByZXR1cm4KICAgIHByaW50KGYieydJRCc6PDE4fSB7J05BTUUnOjwyMH0geydJTUFHRSc6PDEyfSB7J1NUQVRVUyc6PDEwfSB7J0FHRSc6Pjd9IikKICAgIG5vdyA9IF9faW1wb3J0X18oInRpbWUiKS50aW1lKCkKICAgIGZvciBib3ggaW4gYm94ZXM6CiAgICAgICAgYWdlID0gaW50KG5vdyAtIGJveC5nZXQoImNyZWF0ZWRfYXQiLCBub3cpKQogICAgICAgIHByaW50KGYie2JveC5nZXQoJ2lkJywgJycpOjwxOH0ge2JveC5nZXQoJ25hbWUnLCAnJyk6PDIwfSAiCiAgICAgICAgICAgICAgZiJ7Ym94LmdldCgna2luZCcsICcnKTo8MTJ9IHtib3guZ2V0KCdzdGF0dXMnLCAnJyk6PDEwfSB7YWdlOj42fXMiKQoKCmRlZiBjbWRfaW5mbyhhcmdzKToKICAgIGJveCA9IHJlcXVlc3QoIkdFVCIsICIvaW5mbz8iICsgdXJsbGliLnBhcnNlLnVybGVuY29kZSh7ImlkIjogYXJncy5pZH0pKVsiYm94Il0KICAgIF9lbWl0KF9ib3hfbGluZXMoYm94KSBpZiBub3QgYXJncy5qc29uIGVsc2UgYm94LCBhcmdzLmpzb24pCgoKZGVmIGNtZF9uZXQoYXJncyk6CiAgICBkZXRhaWxzID0gcmVxdWVzdCgiR0VUIiwgIi9uZXQ/IiArIHVybGxpYi5wYXJzZS51cmxlbmNvZGUoeyJpZCI6IGFyZ3MuaWR9KSlbIm5ldCJdCiAgICBpZiBhcmdzLmpzb246CiAgICAgICAgcHJpbnQoanNvbi5kdW1wcyhkZXRhaWxzLCBpbmRlbnQ9MikpCiAgICAgICAgcmV0dXJuCiAgICBmb3IgbmFtZSwgdmFsdWUgaW4gZGV0YWlscy5pdGVtcygpOgogICAgICAgIHByaW50KGYiXG49PSB7bmFtZX0gPT1cbnt2YWx1ZX0iKQoKCmRlZiBjbWRfc3RvcChhcmdzKToKICAgIGJveCA9IHJlcXVlc3QoIlBPU1QiLCAiL3N0b3AiLCB7ImlkIjogYXJncy5pZH0pWyJib3giXQogICAgcHJpbnQoZiJTdG9wcGVkIHtib3hbJ2lkJ119ICh7Ym94WydzdGF0dXMnXX0pIikKCgpkZWYgY21kX2V4ZWMoYXJncyk6CiAgICByZXN1bHQgPSByZXF1ZXN0KCJQT1NUIiwgIi9leGVjIiwgeyJpZCI6IGFyZ3MuaWQsICJhcmd2IjogYXJncy5jb21tYW5kfSlbInJlc3VsdCJdCiAgICBpZiByZXN1bHQuZ2V0KCJzdGRvdXQiKToKICAgICAgICBwcmludChyZXN1bHRbInN0ZG91dCJdLCBlbmQ9IiIpCiAgICBpZiByZXN1bHQuZ2V0KCJzdGRlcnIiKToKICAgICAgICBwcmludChyZXN1bHRbInN0ZGVyciJdLCBlbmQ9IiIsIGZpbGU9c3lzLnN0ZGVycikKICAgIHJldHVybiBpbnQocmVzdWx0LmdldCgiZXhpdF9jb2RlIikgb3IgMCkKCgpkZWYgY21kX2hlYWx0aChhcmdzKToKICAgIF9lbWl0KHJlcXVlc3QoIkdFVCIsICIvaGVhbHRoIiksIGFyZ3MuanNvbikKCgpkZWYgY21kX21lbnUoYXJncyk6CiAgICAiIiJQcm9tcHQtZHJpdmVuIHdyYXBwZXIgYXJvdW5kIHNwYXduLiIiIgogICAgZGVmIGFzayhsYWJlbCwgZGVmYXVsdCk6CiAgICAgICAgdmFsdWUgPSBpbnB1dChmIntsYWJlbH0gW3tkZWZhdWx0fV06ICIpLnN0cmlwKCkKICAgICAgICByZXR1cm4gdmFsdWUgb3IgZGVmYXVsdAoKICAgIHByaW50KCJDVEYgY2hpbGQgYm94IikKICAgIGtpbmQgPSBhc2soImltYWdlICh0b29sYm94L3N0YW5kYXJkL2ZvcmVuc2ljcy9yZHApIiwgInRvb2xib3giKQogICAgcHJvZmlsZSA9IGFzaygicHJvZmlsZSAoc21hbGwvbWVkaXVtL2xhcmdlL2dwdS10NCkiLCAic21hbGwiKQogICAgbmV0d29yayA9IGFzaygibmV0d29yayAobm9uZS9sYWJzL3N0YXJ0aW5nLXBvaW50L2JvdGgpIiwgImJvdGgiKQogICAgbmFtZSA9IGFzaygibmFtZSAoYmxhbmsgPSBnZW5lcmF0ZWQpIiwgIiIpCiAgICB0YWlsc2NhbGUgPSBhc2soInRhaWxzY2FsZSAoYXV0by9vbi9vZmYpIiwgImF1dG8iKQogICAgcGFja2FnZXMgPSBhc2soImV4dHJhIGFwdCBwYWNrYWdlcyAoc3BhY2Ugc2VwYXJhdGVkKSIsICIiKQogICAgb3B0aW9ucyA9IHsKICAgICAgICAia2luZCI6IGtpbmQsICJwcm9maWxlIjogcHJvZmlsZSwgIm5ldHdvcmsiOiBuZXR3b3JrLAogICAgICAgICJ0YWlsc2NhbGUiOiB0YWlsc2NhbGUsICJ2b2x1bWUiOiBUcnVlLAogICAgICAgICJwYWNrYWdlcyI6IHBhY2thZ2VzLnNwbGl0KCksCiAgICB9CiAgICBpZiBuYW1lOgogICAgICAgIG9wdGlvbnNbIm5hbWUiXSA9IG5hbWUKICAgIGRvX3NwYXduKG9wdGlvbnMpCgoKZGVmIGJ1aWxkX3BhcnNlcigpOgogICAgcGFyc2VyID0gYXJncGFyc2UuQXJndW1lbnRQYXJzZXIocHJvZz0iZGV2Ym94LWN0bCIsIGRlc2NyaXB0aW9uPSJNYW5hZ2UgQ1RGIGNoaWxkIGJveGVzIikKICAgIHN1YiA9IHBhcnNlci5hZGRfc3VicGFyc2VycyhkZXN0PSJjb21tYW5kIiwgcmVxdWlyZWQ9VHJ1ZSkKCiAgICBzcGF3biA9IHN1Yi5hZGRfcGFyc2VyKCJzcGF3biIsIGhlbHA9ImFsbG9jYXRlIGEgY2hpbGQgYm94IikKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS1raW5kIiwgZGVmYXVsdD0idG9vbGJveCIsCiAgICAgICAgICAgICAgICAgICAgICAgY2hvaWNlcz1bInRvb2xib3giLCAic3RhbmRhcmQiLCAiZm9yZW5zaWNzIiwgInJkcCJdKQogICAgc3Bhd24uYWRkX2FyZ3VtZW50KCItLXByb2ZpbGUiLCBkZWZhdWx0PSJzbWFsbCIsCiAgICAgICAgICAgICAgICAgICAgICAgY2hvaWNlcz1bInNtYWxsIiwgIm1lZGl1bSIsICJsYXJnZSIsICJncHUtdDQiXSkKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS1uZXR3b3JrIiwgZGVmYXVsdD0iYm90aCIsCiAgICAgICAgICAgICAgICAgICAgICAgY2hvaWNlcz1bIm5vbmUiLCAibGFicyIsICJzdGFydGluZy1wb2ludCIsICJib3RoIl0pCiAgICBzcGF3bi5hZGRfYXJndW1lbnQoIi0tdGFpbHNjYWxlIiwgZGVmYXVsdD0iYXV0byIsIGNob2ljZXM9WyJhdXRvIiwgIm9uIiwgIm9mZiJdKQogICAgc3Bhd24uYWRkX2FyZ3VtZW50KCItLW5hbWUiLCBkZWZhdWx0PU5vbmUpCiAgICBzcGF3bi5hZGRfYXJndW1lbnQoIi0tcGFja2FnZSIsIGFjdGlvbj0iYXBwZW5kIiwgZGVmYXVsdD1bXSkKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS1jcHUiLCB0eXBlPWZsb2F0LCBkZWZhdWx0PU5vbmUpCiAgICBzcGF3bi5hZGRfYXJndW1lbnQoIi0tbWVtb3J5IiwgdHlwZT1pbnQsIGRlZmF1bHQ9Tm9uZSkKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS1ncHUiLCBkZWZhdWx0PU5vbmUpCiAgICBzcGF3bi5hZGRfYXJndW1lbnQoIi0tdGltZW91dCIsIHR5cGU9aW50LCBkZWZhdWx0PU5vbmUpCiAgICBzcGF3bi5hZGRfYXJndW1lbnQoIi0taWRsZSIsIHR5cGU9aW50LCBkZWZhdWx0PU5vbmUpCiAgICBzcGF3bi5hZGRfYXJndW1lbnQoIi0tbm8tdm9sdW1lIiwgZGVzdD0idm9sdW1lIiwgYWN0aW9uPSJzdG9yZV9mYWxzZSIsIGRlZmF1bHQ9VHJ1ZSkKICAgIHNwYXduLmFkZF9hcmd1bWVudCgiLS15ZXMiLCBhY3Rpb249InN0b3JlX3RydWUiKQogICAgc3Bhd24uYWRkX2FyZ3VtZW50KCItLWRyeS1ydW4iLCBhY3Rpb249InN0b3JlX3RydWUiKQogICAgc3Bhd24uYWRkX2FyZ3VtZW50KCItLWpzb24iLCBhY3Rpb249InN0b3JlX3RydWUiKQogICAgc3Bhd24uc2V0X2RlZmF1bHRzKGZ1bmM9Y21kX3NwYXduKQoKICAgIGxpc3RpbmcgPSBzdWIuYWRkX3BhcnNlcigibGlzdCIsIGhlbHA9Imxpc3QgdGhpcyBwYXJlbnQncyBjaGlsZHJlbiIpCiAgICBsaXN0aW5nLmFkZF9hcmd1bWVudCgiLS1qc29uIiwgYWN0aW9uPSJzdG9yZV90cnVlIikKICAgIGxpc3Rpbmcuc2V0X2RlZmF1bHRzKGZ1bmM9Y21kX2xpc3QpCgogICAgaW5mbyA9IHN1Yi5hZGRfcGFyc2VyKCJpbmZvIiwgaGVscD0ic2hvdyBvbmUgY2hpbGQiKQogICAgaW5mby5hZGRfYXJndW1lbnQoImlkIikKICAgIGluZm8uYWRkX2FyZ3VtZW50KCItLWpzb24iLCBhY3Rpb249InN0b3JlX3RydWUiKQogICAgaW5mby5zZXRfZGVmYXVsdHMoZnVuYz1jbWRfaW5mbykKCiAgICBuZXQgPSBzdWIuYWRkX3BhcnNlcigibmV0IiwgaGVscD0ic2hvdyBhIGNoaWxkJ3MgbmV0d29yayBkZXRhaWxzIikKICAgIG5ldC5hZGRfYXJndW1lbnQoImlkIikKICAgIG5ldC5hZGRfYXJndW1lbnQoIi0tanNvbiIsIGFjdGlvbj0ic3RvcmVfdHJ1ZSIpCiAgICBuZXQuc2V0X2RlZmF1bHRzKGZ1bmM9Y21kX25ldCkKCiAgICBzdG9wID0gc3ViLmFkZF9wYXJzZXIoInN0b3AiLCBoZWxwPSJ0ZXJtaW5hdGUgYSBjaGlsZCIpCiAgICBzdG9wLmFkZF9hcmd1bWVudCgiaWQiKQogICAgc3RvcC5zZXRfZGVmYXVsdHMoZnVuYz1jbWRfc3RvcCkKCiAgICBleGVjdXRlID0gc3ViLmFkZF9wYXJzZXIoImV4ZWMiLCBoZWxwPSJydW4gYSBjb21tYW5kIGluIGEgY2hpbGQiKQogICAgZXhlY3V0ZS5hZGRfYXJndW1lbnQoImlkIikKICAgIGV4ZWN1dGUuYWRkX2FyZ3VtZW50KCJjb21tYW5kIiwgbmFyZ3M9YXJncGFyc2UuUkVNQUlOREVSKQogICAgZXhlY3V0ZS5zZXRfZGVmYXVsdHMoZnVuYz1jbWRfZXhlYykKCiAgICBoZWFsdGggPSBzdWIuYWRkX3BhcnNlcigiaGVhbHRoIiwgaGVscD0iY2hlY2sgdGhlIGNvbnRyb2xsZXIiKQogICAgaGVhbHRoLmFkZF9hcmd1bWVudCgiLS1qc29uIiwgYWN0aW9uPSJzdG9yZV90cnVlIikKICAgIGhlYWx0aC5zZXRfZGVmYXVsdHMoZnVuYz1jbWRfaGVhbHRoKQoKICAgIG1lbnUgPSBzdWIuYWRkX3BhcnNlcigibWVudSIsIGhlbHA9ImludGVyYWN0aXZlIHNwYXduIHdpemFyZCIpCiAgICBtZW51LnNldF9kZWZhdWx0cyhmdW5jPWNtZF9tZW51KQogICAgcmV0dXJuIHBhcnNlcgoKCmRlZiBtYWluKGFyZ3Y9Tm9uZSk6CiAgICBhcmdzID0gYnVpbGRfcGFyc2VyKCkucGFyc2VfYXJncyhhcmd2KQogICAgcmV0dXJuIGFyZ3MuZnVuYyhhcmdzKQoKCmlmIF9fbmFtZV9fID09ICJfX21haW5fXyI6CiAgICBzeXMuZXhpdChtYWluKCkgb3IgMCkK | base64 -d > /root/runtime/ctf_ctl.py",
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
