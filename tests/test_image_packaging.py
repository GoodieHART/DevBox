"""Structural tests for what each DevBox image ships into its container.

Modal imports the app module inside the container before any function runs, so
every first-party module reachable from `devbox.py` has to be packaged into the
image by `add_local_python_source`. A module that is imported at module level but
not packaged fails at container start with ModuleNotFoundError, before the
function body is ever reached.

`rdp_devbox_image` shipped without `ui.quotes_loader` while
`runtime/shared_runtime.py` imports it at module level, which broke every RDP
launch. These tests inspect the source tree instead of importing Modal, matching
tests/test_gpu_options.py.
"""

import ast
import base64
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
IMAGES = ROOT / "devbox_core" / "images.py"

FIRST_PARTY_ROOTS = {"devbox_core", "runtime", "ui", "integrations"}


def _tree() -> ast.Module:
    return ast.parse(IMAGES.read_text(encoding="utf-8"))


def _image_assignments() -> dict[str, ast.Assign]:
    """Every module-level `<name>_image = ...` assignment."""
    return {
        node.targets[0].id: node
        for node in _tree().body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id.endswith("_image")
    }


def _chained_strings(node: ast.AST, method: str) -> list[str]:
    """String literals passed to every `<...>.<method>(...)` call in a chain."""
    found = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute):
            if sub.func.attr == method:
                found += [
                    arg.value for arg in sub.args if isinstance(arg, ast.Constant)
                ]
    return found


def _packaged_modules() -> dict[str, list[str]]:
    return {
        name: _chained_strings(node.value, "add_local_python_source")
        for name, node in _image_assignments().items()
    }


def _imported_modules(module_name: str) -> set[str]:
    """First-party modules imported at module scope by `module_name`."""
    path = ROOT.joinpath(*module_name.split(".")).with_suffix(".py")
    if not path.exists():
        path = ROOT.joinpath(*module_name.split(".")) / "__init__.py"
    assert path.exists(), f"{module_name} is packaged but has no source file"

    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] in FIRST_PARTY_ROOTS:
                imported.add(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in FIRST_PARTY_ROOTS:
                    imported.add(alias.name)
    return imported


def test_every_image_is_discovered():
    assert set(_packaged_modules()) == {
        "ctf_toolbox_image",
        "standard_devbox_image",
        "cuda_devbox_image",
        "assisted_coding_image",
        "forensic_analysis_image",
        "llm_playroom_image",
        "llamacpp_cpu_image",
        "rdp_devbox_image",
    }


def test_packaged_modules_import_only_packaged_modules():
    """No image may ship a module whose module-level imports it leaves behind."""
    for image, modules in _packaged_modules().items():
        packaged = set(modules)
        for module in modules:
            for dependency in _imported_modules(module):
                assert dependency in packaged, (
                    f"{image} packages {module!r}, which imports {dependency!r} "
                    f"at module level, but never packages {dependency!r}. "
                    "The container will fail with ModuleNotFoundError."
                )


def test_every_image_packages_ui_quotes_loader():
    for image, modules in _packaged_modules().items():
        assert "ui.quotes_loader" in modules, f"{image} dropped ui.quotes_loader"


def test_every_python_source_is_baked_into_the_image():
    """VM Sandboxes get no serve mounts, so mounted sources are missing there.

    The HTB box imports `devbox_core.box_identity` and
    `runtime.tailscale_runtime` inside the sandbox; with copy=False both fail
    with ModuleNotFoundError.
    """
    for node in ast.walk(_tree()):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != "add_local_python_source":
            continue
        keywords = {keyword.arg: keyword.value for keyword in node.keywords}
        copy = keywords.get("copy")
        assert isinstance(copy, ast.Constant) and copy.value is True, (
            "add_local_python_source must pass copy=True so the modules exist "
            "inside a VM Sandbox"
        )


def test_every_image_bakes_the_quote_catalogue():
    # Sandboxes get no add_local_file mounts, so a mounted catalogue leaves
    # the VM quoting the three hardcoded fallbacks.
    text = IMAGES.read_text(encoding="utf-8")
    for name, node in _image_assignments().items():
        segment = ast.get_source_segment(text, node) or ""
        line = next(
            (line for line in segment.splitlines() if '"quotes.json"' in line),
            None,
        )
        assert line is not None, f"{name} has no ui/quotes.json"
        assert "copy=True" in line, (
            f"{name} mounts ui/quotes.json; the launcher would fall back "
            "to the three hardcoded quotes"
        )
        assert segment.index(line) < segment.index(".add_local_python_source("), (
            f"{name} bakes ui/quotes.json after a mount-mode add"
        )


def test_rdp_image_matches_the_standard_image_packaging():
    """The RDP image is a standard image plus desktop packages, nothing less."""
    packaged = _packaged_modules()
    standard = set(packaged["standard_devbox_image"])
    rdp = set(packaged["rdp_devbox_image"])
    assert standard <= rdp, f"rdp image is missing: {sorted(standard - rdp)}"


def test_every_image_packages_the_rdp_quality_module():
    """The VM Sandbox imports it before xrdp starts."""
    for image, modules in _packaged_modules().items():
        assert "runtime.rdp_quality" in modules, (
            f"{image} does not bake runtime.rdp_quality; the desktop cannot "
            "apply a quality profile"
        )


def test_forensic_image_bakes_child_image_source_paths():
    """Child images are built from image objects inside this Function.

    Modal resolves their add_local_* paths against the container filesystem,
    so integrations/ and ui/ must be baked at the same /root paths.
    """
    node = _image_assignments()["forensic_analysis_image"]
    baked = set()
    for sub in ast.walk(node.value):
        if not isinstance(sub, ast.Call) or not isinstance(sub.func, ast.Attribute):
            continue
        if sub.func.attr != "add_local_dir":
            continue
        remote = sub.args[1] if len(sub.args) > 1 else None
        keywords = {keyword.arg: keyword.value for keyword in sub.keywords}
        copy = keywords.get("copy")
        assert isinstance(copy, ast.Constant) and copy.value is True
        if isinstance(remote, ast.Constant):
            baked.add(remote.value)
    assert "/root/integrations" in baked, "child images need baked integrations/"
    assert "/root/ui" in baked, "child images need baked ui/"


def test_devbox_ctl_is_a_standalone_script():
    """The wrapper must not depend on a stale runtime/ctf_ctl.py module."""
    text = IMAGES.read_text(encoding="utf-8")
    assert "python3 -m runtime.ctf_ctl" not in text
    match = re.search(
        r'"printf %s ([A-Za-z0-9+/=]+) \| base64 -d > /usr/local/bin/devbox-ctl"',
        text,
    )
    assert match, "devbox-ctl is not baked from source"
    script = base64.b64decode(match.group(1)).decode()
    assert script.startswith("#!/usr/bin/env python3\n")
    assert script.endswith(
        ROOT.joinpath("runtime", "ctf_ctl.py").read_text(encoding="utf-8")
    )
