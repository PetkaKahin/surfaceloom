"""Command line entry point for SurfaceLoom."""

import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from . import menu, palette, qtengine, theme
from .presentation import color_change


def launch_menu() -> int:
    terminal = shutil.which("xdg-terminal-exec")
    graphical = os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")
    if graphical and terminal:
        archive = Path(sys.argv[0]).resolve()
        entry = [str(archive)] if zipfile.is_zipfile(archive) else ["-m", "surfaceloom"]
        command = [terminal, "--title=SurfaceLoom", "--", sys.executable, *entry, "--interactive"]
        if subprocess.run(command, check=False).returncode == 0:
            return 0
    return menu.run()


def main() -> int:
    if len(sys.argv) == 1:
        return launch_menu()
    if sys.argv[1:] == ["--interactive"]:
        return menu.run()

    parser = argparse.ArgumentParser(description="Apply a portable desktop color profile")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "apply"):
        command = commands.add_parser(name)
        command.add_argument("profile", type=Path)
        command.add_argument("--scheme", type=Path, help="Override the QtEngine color scheme path")
    commands.add_parser("history", help="List saved color changes")
    rollback = commands.add_parser("rollback", help="Undo the latest change or restore a saved version")
    rollback.add_argument("version", type=int, nargs="?")
    rollback.add_argument("--before", action="store_true", help="Restore the state before this version")
    args = parser.parse_args()
    if args.command == "rollback" and args.before and args.version is None:
        rollback.error("--before requires a version")

    try:
        if args.command == "history":
            entries = theme.history()
            if not entries:
                print("No saved changes.")
            targets = {target.path: target for target in palette.discover()}
            for entry in reversed(entries):
                edit = theme.snapshot(entry)
                timestamp = entry["at"]
                date = datetime.fromisoformat(timestamp).astimezone().strftime("%Y-%m-%d %H:%M:%S") if timestamp else "Unknown date"
                print(f"#{entry['id']}  {date}  {entry['action']}  {color_change(edit, targets.get(edit.path))}")
            return 0
        if args.command == "rollback":
            edit = theme.rollback(args.version, before=args.before)
            target = next((target for target in palette.discover() if target.path == edit.path), None)
            print(color_change(edit, target) if edit.before != edit.after else "Already at this version.")
            return 0

        field, color = palette.read_profile(args.profile)
        if field == "selection_color":
            path = args.scheme or qtengine.configured_scheme(
                theme.xdg_home("XDG_CONFIG_HOME", ".config")
            )
            target = palette.qt_palette(path)
        else:
            if args.scheme is not None:
                raise ValueError("--scheme is only supported for Qt selection")
            target = next((item for item in palette.discover() if field in item.fields), None)
            if target is None:
                raise ValueError("Omarchy Shell theme is unavailable")
        edit = target.plan(field, color)
        changed = target.colors(edit.before, field) != target.colors(edit.after, field)
        if changed and args.command == "apply":
            changed = theme.apply(edit)
        print(color_change(edit, target, field) if changed else "Already applied.")
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"surfaceloom: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
