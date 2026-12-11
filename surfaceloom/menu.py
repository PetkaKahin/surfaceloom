"""Interactive entry point. The database is closed while waiting for input."""

import curses
import os
import re
import sqlite3
import sys
from datetime import datetime
from textwrap import wrap

from . import qtengine, theme

MESSAGES = {
    "edit": ("Change color", "Изменить цвет"),
    "history": ("History and restore", "История и откат"),
    "language": ("Language / Язык", "Язык / Language"),
    "exit": ("Exit", "Выход"),
    "main": ("Theme editor", "Редактор темы"),
    "navigate": ("↑ ↓ Move    Enter Select    Esc Back", "↑ ↓ Выбор    Enter Открыть    Esc Назад"),
    "dismiss": ("Enter or Esc to go back", "Enter или Esc — назад"),
    "color": ("Enter a color like #6699EE", "Введите цвет, например #6699EE"),
    "original": ("Original color", "Исходный цвет"),
    "cancel": ("Cancel", "Отмена"),
    "save": ("Apply", "Применить"),
    "restore": ("Restore", "Восстановить"),
    "previous": ("Before", "Было"),
    "next": ("After", "Будет"),
    "invalid_color": ("Use six hex digits after #.", "Введите # и шесть цифр или букв A–F."),
    "already": ("This color is already applied.", "Этот цвет уже применён."),
    "empty": ("No saved changes yet.", "История пока пуста."),
    "applied": ("Applied.", "Цвет применён."),
    "restored": ("Restored.", "Цвет восстановлен."),
    "refresh": (
        "If the color has not changed on screen, reopen the Qt application.",
        "Если цвет на экране не обновился, откройте Qt-приложение заново.",
    ),
    "unknown_date": ("Date unknown", "Дата неизвестна"),
    "terminal": ("Open SurfaceLoom in a terminal.", "Откройте SurfaceLoom в терминале."),
    "error": ("Could not complete the action.", "Не удалось выполнить действие."),
    "conflict": (
        "The theme file was changed outside SurfaceLoom. Your edits were preserved.",
        "Файл темы изменён вне SurfaceLoom. Ваши правки сохранены.",
    ),
    "unavailable": ("QtEngine configuration was not found.", "Конфигурация QtEngine не найдена."),
}


def language_file():
    return theme.state_directory() / "language"


def preferred_language() -> int:
    try:
        stored = language_file().read_text(encoding="utf-8").strip()
        if stored in ("ru", "en"):
            return int(stored == "ru")
    except FileNotFoundError:
        pass
    locale = next((os.environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG")
                   if os.environ.get(key)), "")
    return int(locale.lower().startswith("ru"))


class Menu:
    def __init__(self, screen, language: int):
        self.screen = screen
        self.language = language
        self.colors = curses.has_colors() and "NO_COLOR" not in os.environ
        if self.colors:
            curses.use_default_colors()

    def text(self, key: str) -> str:
        return MESSAGES[key][self.language]

    def draw(self, row, column, value, style=0):
        height, width = self.screen.getmaxyx()
        if 0 <= row < height - 1 and column < width - 1:
            self.screen.addnstr(row, column, value, width - column - 1, style)

    def start_screen(self, title):
        self.screen.erase()
        self.draw(0, 2, "SurfaceLoom", curses.A_BOLD)
        self.draw(2, 2, title, curses.A_BOLD)

    def footer(self, hint):
        self.draw(self.screen.getmaxyx()[0] - 2, 2, hint, curses.A_DIM)

    def palette(self, row, column, colors):
        for color in colors:
            if self.colors and curses.COLORS >= 256:
                rgb = bytes.fromhex(color[1:])
                red, green, blue = (min(range(6), key=lambda i: abs(channel - (0, 95, 135, 175, 215, 255)[i]))
                                    for channel in rgb)
                background = 16 + 36 * red + 6 * green + blue
                if background < curses.COLOR_PAIRS:
                    curses.init_pair(background, -1, background)
                    self.draw(row, column, "   ", curses.color_pair(background))
            self.draw(row, column + 4, color)
            column += 13

    def choose(self, title, options, *, preview=None, selected=0):
        while True:
            self.start_screen(title)
            row = 4
            if preview is not None and self.screen.getmaxyx()[0] >= 11:
                self.draw(row, 2, self.text("previous"))
                self.palette(row, 11, qtengine.selection_colors(preview.before))
                self.draw(row + 1, 2, self.text("next"))
                self.palette(row + 1, 11, qtengine.selection_colors(preview.after))
                row += 3
            height, width = self.screen.getmaxyx()
            visible = max(1, height - row - 3)
            first = max(0, selected - visible + 1)
            for index in range(first, min(first + visible, len(options))):
                label, colors = options[index]
                line = row + index - first
                highlighted = index == selected
                self.draw(line, 2, ("> " if highlighted else "  ") + label,
                          curses.A_REVERSE if highlighted else 0)
                if width >= 45:
                    self.palette(line, 34, colors)
            self.footer(self.text("navigate"))
            if height < 8:
                self.draw(1, 2, options[selected][0])
            self.screen.refresh()
            key = self.screen.get_wch()
            if key in (curses.KEY_UP, "k"):
                selected = (selected - 1) % len(options)
            elif key in (curses.KEY_DOWN, "j"):
                selected = (selected + 1) % len(options)
            elif key in ("\n", "\r", curses.KEY_ENTER):
                return selected
            elif key in ("\x1b", "q"):
                return None

    def notice(self, *messages):
        while True:
            self.start_screen(messages[0])
            row = 4
            for message in messages[1:]:
                for line in wrap(message, width=max(10, self.screen.getmaxyx()[1] - 4)):
                    self.draw(row, 2, line)
                    row += 1
            self.footer(self.text("dismiss"))
            self.screen.refresh()
            if self.screen.get_wch() in ("\n", "\r", curses.KEY_ENTER, "\x1b", "q"):
                return

    def error(self, error):
        detail = str(error)
        if detail.startswith(("Color scheme changed", "Unfinished change conflicts")):
            self.notice(self.text("conflict"))
        elif detail.startswith("QtEngine configuration is unavailable"):
            self.notice(self.text("unavailable"))
        else:
            self.notice(self.text("error"), detail)

    def active_scheme(self):
        return qtengine.configured_scheme(theme.xdg_home("XDG_CONFIG_HOME", ".config")).resolve()

    def change_color(self):
        color = "#"
        invalid = False
        while True:
            self.start_screen(self.text("edit"))
            self.draw(4, 2, self.text("color"))
            self.draw(6, 2, color + "_", curses.A_BOLD)
            if invalid:
                self.draw(8, 2, self.text("invalid_color"))
            self.footer(self.text("navigate"))
            self.screen.refresh()
            key = self.screen.get_wch()
            if key == "\x1b":
                return
            if key in ("\n", "\r", curses.KEY_ENTER):
                if re.fullmatch(r"#[a-fA-F0-9]{6}", color):
                    break
                invalid = True
            elif key in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                color = color[:-1] or "#"
            elif isinstance(key, str) and key in "0123456789abcdefABCDEF" and len(color) < 7:
                color += key.upper()

        edit = qtengine.plan_selection(self.active_scheme(), color)
        if edit.before == edit.after:
            self.notice(self.text("already"))
            return
        options = [(self.text(key), ()) for key in ("save", "cancel")]
        if self.choose(self.text("edit"), options, preview=edit) == 0:
            theme.apply(edit)
            self.notice(self.text("applied"), self.text("refresh"))

    def restore(self):
        all_entries = theme.history()
        if not all_entries:
            self.notice(self.text("empty"))
            return
        scheme = self.active_scheme()
        entries = [entry for entry in all_entries if entry["path"] == str(scheme)]
        if not entries:
            self.notice(self.text("empty"))
            return
        latest = theme.snapshot(entries[-1])
        targets = [(entry, False) for entry in reversed(entries)] + [(entries[0], True)]
        options = []
        for record, original in targets:
            timestamp = record["at"]
            date = (datetime.fromisoformat(timestamp).astimezone().strftime("%Y-%m-%d %H:%M")
                    if timestamp else self.text("unknown_date"))
            edit = theme.snapshot(record)
            label = self.text("original") if original else f"#{record['id']}  {date}"
            options.append((label, qtengine.selection_colors(edit.before if original else edit.after)))
        choice = self.choose(self.text("history"), options)
        if choice is None:
            return

        target, original = targets[choice]
        selected = theme.snapshot(target)
        destination = selected.before if original else selected.after
        preview = theme.Edit(selected.path, latest.after, destination)
        if preview.before == preview.after:
            self.notice(self.text("already"))
            return
        options = [(self.text(key), ()) for key in ("restore", "cancel")]
        if self.choose(self.text("history"), options, preview=preview) == 0:
            theme.rollback(target["id"], before=original, expected=preview.before)
            self.notice(self.text("restored"), self.text("refresh"))

    def change_language(self):
        choice = self.choose(self.text("language"), [("English", ()), ("Русский", ())],
                             selected=self.language)
        if choice is not None:
            path = language_file()
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            theme.replace_file(path, b"ru\n" if choice else b"en\n", 0o600)
            self.language = choice

    def run(self):
        actions = (self.change_color, self.restore, self.change_language)
        selected = 0
        while True:
            options = [(self.text(key), ()) for key in ("edit", "history", "language", "exit")]
            choice = self.choose(self.text("main"), options, selected=selected)
            if choice is None or choice == len(actions):
                return 0
            selected = choice
            try:
                actions[choice]()
            except (OSError, ValueError, sqlite3.Error) as error:
                self.error(error)


def run() -> int:
    language = preferred_language()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print(MESSAGES["terminal"][language], file=sys.stderr)
        return 1
    try:
        curses.set_escdelay(50)
        return curses.wrapper(lambda screen: Menu(screen, language).run())
    except KeyboardInterrupt:
        return 0
    except curses.error as error:
        print(f'{MESSAGES["terminal"][language]} ({error})', file=sys.stderr)
        return 1
