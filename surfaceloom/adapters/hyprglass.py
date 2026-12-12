"""Private, ABI-specific build of the HyprGlass release pinned for Hyprland 0.57.2."""

from collections.abc import Callable
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..theme import replace_file, xdg_home

HYPRLAND_COMMIT = "11cbc6c577b84ffb1edf4df3fc5b6128c3ae6947"
PLUGIN_COMMIT = "56714382e7ee6a46826bc8586f6d68b662c60c8a"
REPOSITORY = "https://github.com/hyprnux/hyprglass.git"


def build_path(version: dict, config: Path) -> Path | None:
    if version.get("commit") != HYPRLAND_COMMIT:
        return None
    if not all(shutil.which(tool) for tool in ("git", "make", "g++", "pkg-config", "wayland-scanner")):
        return None
    try:
        # The release binary can target different system libraries even on the same Hyprland tag.
        packages = ("hyprland", "hyprgraphics", "hyprutils", "hyprlang", "aquamarine")
        versions = subprocess.check_output(["pkg-config", "--modversion", *packages], timeout=3,
                                           stderr=subprocess.DEVNULL)
        includes = subprocess.check_output(["pkg-config", "--cflags-only-I", "hyprland"],
                                           text=True, timeout=3)
        headers = (Path(arg[2:]) / "src/version.h" for arg in shlex.split(includes) if arg.startswith("-I"))
        if not any(header.is_file() and HYPRLAND_COMMIT in header.read_text() for header in headers):
            return None
        abi = hashlib.sha256(versions).hexdigest()[:16]
        path = xdg_home("XDG_CACHE_HOME", ".cache") / "surfaceloom" / f"hyprglass-1.2.0-{abi}.so"
        plugins = json.loads(subprocess.check_output(["hyprctl", "-j", "plugin", "list"], timeout=3))
        if any(p["name"] == "hyprglass" for p in plugins) and str(path) not in config.read_text():
            return None
        return path
    except (ValueError, OSError, subprocess.SubprocessError):
        return None


def prepare(path: Path, report: Callable[[str], None]) -> None:
    if path.is_file():
        return
    with tempfile.TemporaryDirectory(prefix="surfaceloom-glass-") as directory:
        source = Path(directory) / "src"
        report("glass_download")
        subprocess.run(["git", "clone", "--quiet", "--depth=1", "--branch=v1.2.0", REPOSITORY, str(source)],
                       check=True, capture_output=True, timeout=60, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        report("glass_verify")
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
        if commit != PLUGIN_COMMIT:
            raise ValueError("Unexpected HyprGlass release commit")
        flags = "-O2 -fPIC -fno-gnu-unique -std=c++23 -DHYPRGLASS_VERSION=" + shlex.quote('"1.2.0"')
        report("glass_compile")
        subprocess.run(["make", "-j2", "CXX=g++", f"CXXFLAGS={flags}"],
                       cwd=source, check=True, capture_output=True, timeout=600)
        report("glass_install")
        path.parent.mkdir(parents=True, exist_ok=True)
        replace_file(path, (source / "hyprglass.so").read_bytes(), 0o600)
