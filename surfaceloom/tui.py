"""Shared terminal layout and styling for SurfaceLoom screens."""

import curses
import os
from unicodedata import combining, east_asian_width


def cell_width(char: str) -> int:
    if combining(char):
        return 0
    return 2 if east_asian_width(char) in ("W", "F") else 1


def fit(text: str, width: int) -> str:
    end = 0
    for char in text:
        width -= cell_width(char)
        if width < 0:
            break
        end += 1
    return text[:end]


class View:
    def __init__(self, screen):
        self.screen = screen
        self.colors = curses.has_colors() and "NO_COLOR" not in os.environ
        self.styles = {
            "brand": curses.A_BOLD,
            "heading": curses.A_BOLD,
            "muted": curses.A_DIM,
            "selected": curses.A_REVERSE | curses.A_BOLD,
            "update": curses.A_BOLD | curses.A_UNDERLINE,
            "update_selected": curses.A_REVERSE | curses.A_BOLD,
        }
        if self.colors:
            curses.use_default_colors()
            rich = curses.COLORS >= 256
            pairs = (
                ("brand", 16 if rich else curses.COLOR_BLACK, 183 if rich else curses.COLOR_MAGENTA),
                ("heading", 183 if rich else curses.COLOR_MAGENTA, -1),
                ("selected", 255 if rich else curses.COLOR_WHITE, 60 if rich else curses.COLOR_BLUE),
                ("update", 16 if rich else curses.COLOR_BLACK, 79 if rich else curses.COLOR_CYAN),
                ("update_selected", 16 if rich else curses.COLOR_BLACK, 122 if rich else curses.COLOR_CYAN),
            )
            for index, (role, foreground, background) in enumerate(pairs, start=1):
                if index < curses.COLOR_PAIRS:
                    curses.init_pair(index, foreground, background)
                    self.styles[role] = curses.color_pair(index) | curses.A_BOLD
        try:
            curses.curs_set(0)
        except curses.error:
            pass

    def start(self, title: str) -> None:
        self.screen.erase()
        self.height, columns = self.screen.getmaxyx()
        self.width = min(78, max(1, columns - 2))
        self.left = max(0, (columns - self.width) // 2)
        compact = self.height < 12
        self.top = 3 if compact else 5
        self.bottom = self.height - (1 if compact else 3)
        self.put(0, 0, " ◈ SurfaceLoom ", "brand")
        self.put(1 if compact else 2, 0, title, "heading")
        if not compact:
            self.put(3, 0, "─" * self.width, "muted")

    def put(self, row: int, column: int, text: str, role: str = "", *, limit: int | None = None) -> None:
        width = self.width - column
        if limit is not None:
            width = min(width, limit)
        if 0 <= row < self.height - 1 and width > 0:
            self.screen.addstr(row, self.left + column, fit(text, width), self.styles.get(role, 0))

    def footer(self, hint: str) -> None:
        if self.height >= 12:
            self.put(self.bottom, 0, "─" * self.width, "muted")
            self.put(self.bottom + 1, 0, hint, "muted")

    def swatches(self, row: int, column: int, colors: tuple[str, ...], role: str = "",
                 *, show_codes: bool = True) -> None:
        spacing = 12 if show_codes else 5
        block = 3 if show_codes else 5
        for color in colors:
            if column + (11 if show_codes else block) > self.width:
                break
            self.swatch(row, column, color, block, role)
            if show_codes:
                self.put(row, column + 4, color, role)
            column += spacing

    def swatch(self, row: int, column: int, color: str, width: int, role: str) -> None:
        if self.colors and curses.COLORS >= 256:
            rgb = bytes.fromhex(color[1:])
            red, green, blue = (min(range(6), key=lambda index: abs(channel - (0, 95, 135, 175, 215, 255)[index]))
                                for channel in rgb)
            background = 16 + 36 * red + 6 * green + blue
            if background < curses.COLOR_PAIRS:
                curses.init_pair(background, background, background)
                self.screen.addstr(row, self.left + column, " " * width, curses.color_pair(background))
                return
        if width > 3:
            self.put(row, column, "■" * width, role)

    def option(self, row: int, label: str, colors: tuple[str, ...], *, icon: str,
               selected: bool, update: bool, show_codes: bool = True) -> None:
        role = ("update_selected" if selected else "update") if update else ("selected" if selected else "")
        if role:
            self.put(row, 0, " " * self.width, role)
        spacing = 12 if show_codes else 5
        colors = colors[:max(0, (self.width - 28) // spacing)]
        swatch_column = self.width - spacing * len(colors)
        marker = "❯" if selected else " "
        self.put(row, 0, f" {marker} {icon}  {label}", role, limit=swatch_column - 1)
        self.swatches(row, swatch_column, colors, role, show_codes=show_codes)
