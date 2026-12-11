"""Edit the machine-level overrides read by Omarchy Shell."""

import re
from pathlib import Path

from .theme import Edit, read_scheme

# Omarchy Shell reads these files under HOME even with XDG overrides.
KEYS = {
    "bar_background": ("bar", "background"),
    "bar_text": ("bar", "text"),
    "popup_background": ("popups", "background"),
    "notification_background": ("notifications", "background"),
}
HEADER = re.compile(r"[ \t]*\[([a-zA-Z0-9_-]+)\][ \t]*(?:#[^\r\n]*)?(?:\r?\n)?")
KEY = re.compile(r"([ \t]*([a-zA-Z0-9_-]+)[ \t]*=[ \t]*)(.*?)(\r?\n)?")
VALUE = re.compile(r"""(?:"([^"]+)"|'([^']+)'|([^#]*?))([ \t]*(?:#.*)?)""")
HEX = re.compile(r"#[a-fA-F0-9]{6}")


def theme_path(home: Path) -> Path:
    return home / ".local/state/omarchy/current/theme"


def configured_shell(home: Path) -> Path | None:
    parent = home / ".config/omarchy"
    if parent.is_dir() and (theme_path(home) / "shell.toml").is_file():
        return (parent / "shell.toml").resolve()
    return None


def parse_lines(lines):
    section = None
    for index, line in enumerate(lines):
        if header := HEADER.fullmatch(line):
            section = header[1]
        elif assignment := KEY.fullmatch(line):
            value = VALUE.fullmatch(assignment[3])
            if value:
                yield section, index, assignment, value


def values(content: bytes | None):
    return {
        (section, assignment[2]): value[1] or value[2] or value[3]
        for section, _, assignment, value in parse_lines((content or b"").decode("utf-8").splitlines())
    }


def fallback_colors(home: Path):
    directory = theme_path(home)
    shell = values((directory / "shell.toml").read_bytes())
    colors_file = directory / "colors.toml"
    colors = values(colors_file.read_bytes()) if colors_file.is_file() else {}
    foreground = colors.get((None, "foreground")) or colors.get((None, "color7")) or "#CACCCC"
    background = colors.get((None, "background")) or colors.get((None, "color0")) or "#101315"
    return {key: shell.get(key) or (foreground if key[1] == "text" else background)
            for key in KEYS.values()}


def plan_color(path: Path, field: str, color: str) -> Edit:
    section, key = KEYS[field]
    before = read_scheme(path)
    text = (before or b"").decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    found = [(index, assignment, value)
             for current, index, assignment, value in parse_lines(lines)
             if (current, assignment[2]) == (section, key)]
    if found:
        for index, assignment, value in found:
            lines[index] = f'{assignment[1]}"{color}"{value[4]}{assignment[4] or ""}'
    else:
        headers = [index for index, line in enumerate(lines)
                   if (match := HEADER.fullmatch(line)) and match[1] == section]
        line = f'{key} = "{color}"{newline}'
        if headers:
            index = headers[-1]
            if not lines[index].endswith("\n"):
                lines[index] += newline
            lines.insert(index + 1, line)
        else:
            separator = newline if text.endswith("\n") else newline * 2 if text else ""
            lines.append(f"{separator}[{section}]{newline}{line}")
    return Edit(path, before, "".join(lines).encode("utf-8"))
