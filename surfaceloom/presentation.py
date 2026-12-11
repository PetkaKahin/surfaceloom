"""Terminal rendering for theme colors."""

import os
import sys

from . import palette, qtengine, theme


def swatches(colors: tuple[str, ...]) -> str:
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.environ.get("TERM") == "dumb":
        return "  ".join(colors) or "—"
    samples = []
    for color in colors:
        red, green, blue = bytes.fromhex(color[1:])
        samples.append(f"\033[48;2;{red};{green};{blue}m    \033[0m {color}")
    return "  ".join(samples) or "—"


def color_change(edit: theme.Edit, target: palette.Palette | None = None,
                 field: str | None = None) -> str:
    if target is None:
        before = qtengine.selection_colors(edit.before or b"")
        after = qtengine.selection_colors(edit.after or b"")
    else:
        before = target.colors(edit.before, field)
        after = target.colors(edit.after, field)
    return f"{swatches(before)}  →  {swatches(after)}"
