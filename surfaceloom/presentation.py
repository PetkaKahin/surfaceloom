"""Terminal rendering for theme colors."""

import os
import sys

from . import theme
from .adapters.base import Adapter


def swatches(colors: tuple[str, ...]) -> str:
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return "  ".join(colors) or "—"
    samples = []
    for color in colors:
        red, green, blue = bytes.fromhex(color[1:])
        samples.append(f"\033[48;2;{red};{green};{blue}m    \033[0m {color}")
    return "  ".join(samples) or "—"


def color_change(edit: theme.Edit, target: Adapter | None) -> str:
    before = target.colors(edit.before) if target else ()
    after = target.colors(edit.after) if target else ()
    return f"{swatches(before)}  →  {swatches(after)}"
