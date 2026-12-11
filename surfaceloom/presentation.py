"""Terminal rendering for theme colors."""

import os
import sys

from . import qtengine, theme


def swatches(content: bytes) -> str:
    colors = qtengine.selection_colors(content)
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return "  ".join(colors) or "—"
    samples = []
    for color in colors:
        red, green, blue = bytes.fromhex(color[1:])
        samples.append(f"\033[48;2;{red};{green};{blue}m    \033[0m {color}")
    return "  ".join(samples) or "—"


def color_change(edit: theme.Edit) -> str:
    return f"{swatches(edit.before)}  →  {swatches(edit.after)}"
