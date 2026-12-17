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

from . import adapters, editor, menu, profile, theme
from .i18n import Translations
from .presentation import color_change, swatches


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
            targets = {target.path: target for target in adapters.discover()}
            for entry in reversed(entries):
                group = entry["batch_id"]
                if group is not None and group != entry["id"]:
                    continue
                edit = theme.snapshot(entry)
                timestamp = entry["at"]
                date = datetime.fromisoformat(timestamp).astimezone().strftime("%Y-%m-%d %H:%M:%S") if timestamp else "Unknown date"
                if group is None:
                    target = adapters.for_snapshot(edit, targets)
                    description = color_change(edit, target)
                else:
                    description = entry["theme_name"]
                print(f"#{entry['id']}  {date}  {entry['action']}  {description}")
            return 0
        if args.command == "rollback":
            entries = theme.history()
            selected = (entries[-1] if entries else None) if args.version is None else next(
                (entry for entry in entries if entry["id"] == args.version), None
            )
            if selected is not None and selected["batch_id"] is not None:
                version = selected["batch_id"]
                before = args.version is None or args.before
                preview = theme.theme_rollback_plan(version, entries, before=before)
                changed = theme.rollback_theme(version, preview, before=before)
                print(f"Restored {selected['theme_name']}." if changed else "Already at this version.")
                if changed:
                    hints = editor.refresh_restored(preview)
                    if hints:
                        translations = Translations()
                        for hint in hints:
                            print(translations.text(hint), file=sys.stderr)
                return 0
            edit = theme.rollback(args.version, before=args.before)
            targets = {target.path: target for target in adapters.discover()}
            target = adapters.for_snapshot(edit, targets)
            if edit.before != edit.after and edit.path in targets:
                editor.refresh((targets[edit.path],))
            print(color_change(edit, target) if edit.before != edit.after else "Already at this version.")
            return 0

        field, color = profile.read_profile(args.profile)
        target = adapters.for_field(field, scheme=args.scheme)
        preview = editor.plan_color(target, field, color)
        changed = preview.apply() if args.command == "apply" else preview.changed
        if changed and args.command == "apply":
            editor.refresh((target,))
        print(f"{swatches(preview.before)}  →  {swatches(preview.after)}" if changed else "Already applied.")
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"surfaceloom: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
