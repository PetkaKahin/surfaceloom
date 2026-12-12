#!/usr/bin/env python3
"""Install SurfaceLoom for the current Linux user using the Python standard library."""

import argparse
import fcntl
import io
import os
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("SurfaceLoom requires Python 3.11 or newer.")

from surfaceloom.theme import replace_file, xdg_home
from surfaceloom.updates import REVISION_FILE, archive_revision, checkout_revision

ROOT = Path(__file__).resolve().parent
APP_ID = "surfaceloom"
ARCHIVE_MARKER = "surfaceloom/__main__.py"


def build_application():
    content = io.BytesIO()
    content.write(b"#!/usr/bin/env python3\n")
    with zipfile.ZipFile(content, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("__main__.py", "from surfaceloom.__main__ import main\nraise SystemExit(main())\n")
        if revision := checkout_revision(ROOT):
            archive.writestr(REVISION_FILE, revision + "\n")
        package = ROOT / "surfaceloom"
        sources = [*package.rglob("*.py"), *package.glob("locales/*.json"),
                   *package.glob("themes/*.toml"), *package.glob("native/*")]
        for source in sorted(sources):
            archive.write(source, source.relative_to(ROOT).as_posix())
    return content.getvalue()


def desktop_entry(executable: Path) -> bytes:
    # Desktop entries parse escapes once before parsing the quoted Exec argument.
    argument = str(executable).replace("%", "%%")
    argument = "".join("\\" + character if character in '\\"$`' else character
                       for character in argument)
    argument = argument.replace("\\", "\\\\")
    return f"""[Desktop Entry]
Type=Application
Name=SurfaceLoom
Comment=Edit colors and restore previous theme versions
Comment[ru]=Редактирование цветов и откат темы
Exec="{argument}" --interactive
Icon={APP_ID}
Terminal=true
Categories=Settings;DesktopSettings;
""".encode()


def installed_archive(path):
    if path.is_symlink() or not zipfile.is_zipfile(path):
        return False
    with zipfile.ZipFile(path) as archive:
        return ARCHIVE_MARKER in archive.namelist()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uninstall", action="store_true", help="Remove the app and preserve theme history")
    parser.add_argument("--expected-revision", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.uninstall and args.expected_revision is not None:
        parser.error("--expected-revision cannot be used with --uninstall")
    return install(args)


def install(args):
    data = xdg_home("XDG_DATA_HOME", ".local/share")
    executable = Path.home() / ".local/bin" / APP_ID
    desktop = data / "applications" / f"{APP_ID}.desktop"
    icon = ROOT / "assets" / f"{APP_ID}.png"
    target_icon = data / "icons/hicolor/256x256/apps" / icon.name

    try:
        executable.parent.mkdir(parents=True, exist_ok=True)
        with (executable.parent / ".surfaceloom-install.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            install_files(args, executable, desktop, icon, target_icon)
        if updater := shutil.which("update-desktop-database"):
            if desktop.parent.is_dir():
                subprocess.run([updater, str(desktop.parent)], check=False)
    except (OSError, ValueError, ImportError) as error:
        print(f"surfaceloom: {error}", file=sys.stderr)
        return 1
    return 0


def install_files(args, executable, desktop, icon, target_icon):
    if os.path.lexists(executable) and not installed_archive(executable):
        raise ValueError(f"{executable} belongs to another installation. Remove that installation first.")
    if args.expected_revision is not None and archive_revision(executable) != args.expected_revision:
        raise ValueError("The installed build changed. Reopen SurfaceLoom and check again.")
    if args.uninstall:
        for path in (desktop, target_icon, executable):
            path.unlink(missing_ok=True)
        print("SurfaceLoom removed. Theme history was preserved.")
        return

    import curses  # Verify that this Python build includes terminal support.
    image = icon.read_bytes()
    if image[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", image[16:24]) != (256, 256):
        raise ValueError("Expected a 256×256 PNG app icon.")
    files = (
        (target_icon, image, 0o644),
        (desktop, desktop_entry(executable), 0o644),
        (executable, build_application(), 0o755),
    )
    for path, content, mode in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        replace_file(path, content, mode)
    print(f"SurfaceLoom installed. Open it from the application menu or run {executable}.")
    if shutil.which(APP_ID) != str(executable):
        print("Add ~/.local/bin to PATH to use the short command surfaceloom.")


if __name__ == "__main__":
    raise SystemExit(main())
