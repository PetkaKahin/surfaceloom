"""Interactive entry point. The database is closed while waiting for input."""

import curses
import locale
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from textwrap import wrap

from . import adapters, catalog, editor, i18n, theme, updates
from .adapters.base import Adapter


class Menu:
    def __init__(self, screen, translations: i18n.Translations, update: updates.UpdateCheck):
        self.screen = screen
        self.translations = translations
        self.update = update
        self.colors = curses.has_colors() and "NO_COLOR" not in os.environ
        if self.colors:
            curses.use_default_colors()

    def text(self, key: str) -> str:
        return self.translations.text(key)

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

    def choose(self, title, options, *, preview=None, selected=0, home=False):
        showing_update = bool(home and self.update.available)
        while True:
            items = options
            if home:
                self.update.poll()
                if self.update.available:
                    if not showing_update and selected == len(options) - 1:
                        selected += 1
                    showing_update = True
                    items = [*options[:-1], (self.text("update_available"), ()), options[-1]]
            self.start_screen(title)
            row = 4
            if preview is not None and self.screen.getmaxyx()[0] >= 11:
                self.draw(row, 2, self.text("previous"))
                self.palette(row, 11, preview[0])
                self.draw(row + 1, 2, self.text("next"))
                self.palette(row + 1, 11, preview[1])
                row += 3
            height, width = self.screen.getmaxyx()
            visible = max(1, height - row - 3)
            first = max(0, selected - visible + 1)
            for index in range(first, min(first + visible, len(items))):
                label, colors = items[index]
                line = row + index - first
                highlighted = index == selected
                self.draw(line, 2, ("> " if highlighted else "  ") + label,
                          curses.A_REVERSE if highlighted else 0)
                if width >= 45:
                    self.palette(line, 34, colors)
            self.footer(self.text("navigate"))
            if height < 8:
                self.draw(1, 2, items[selected][0])
            self.screen.refresh()
            waiting = home and self.update.pending
            if waiting:
                self.screen.timeout(200)
            try:
                key = self.screen.get_wch()
            except curses.error:
                if waiting:
                    continue
                raise
            finally:
                if waiting:
                    self.screen.timeout(-1)
            if key in (curses.KEY_UP, "k"):
                selected = (selected - 1) % len(items)
            elif key in (curses.KEY_DOWN, "j"):
                selected = (selected + 1) % len(items)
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
        if detail.startswith(("Theme file changed", "Unfinished change conflicts")):
            self.notice(self.text("conflict"))
        else:
            self.notice(self.text("error"), detail)

    def change_color(self):
        choices = [(target, field) for target in adapters.discover() for field in target.fields]
        if not choices:
            self.notice(self.text("no_surfaces"))
            return
        options = [(self.text(field), target.colors(theme.read_scheme(target.path), field))
                   for target, field in choices]
        choice = self.choose(self.text("edit"), options)
        if choice is None:
            return
        target, field = choices[choice]
        title, current = options[choice]
        color = "#"
        invalid = False
        while True:
            self.start_screen(title)
            self.draw(4, 2, self.text("previous"))
            self.palette(4, 11, current)
            self.draw(6, 2, self.text("color"))
            self.draw(8, 2, color + "_", curses.A_BOLD)
            if invalid:
                self.draw(10, 2, self.text("invalid_color"))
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

        self.preview_color(target, field, color, title)

    def theme_catalog(self):
        themes = catalog.themes()
        if not themes:
            self.notice(self.text("empty_catalog"))
            return
        selected = 0
        while True:
            options = [(item.name, tuple(item.colors.values())[:3]) for item in themes]
            choice = self.choose(self.text("catalog"), options, selected=selected)
            if choice is None:
                return
            selected = choice
            item = themes[choice]
            choices = [(target, field) for target in adapters.discover()
                       for field in target.fields if field in item.colors]
            if not choices:
                self.notice(self.text("no_surfaces"))
                continue

            field_index = 0
            while True:
                fields = [(self.text(field), (item.colors[field],)) for _, field in choices]
                choice = self.choose(item.name, fields, selected=field_index)
                if choice is None:
                    break
                field_index = choice
                target, field = choices[choice]
                self.preview_color(target, field, item.colors[field], self.text(field))

    def preview_color(self, target: Adapter, field: str, color: str, title: str):
        preview = editor.plan_color(target, field, color)
        if not preview.changed:
            self.notice(self.text("already"))
            return
        options = [(self.text(key), ()) for key in ("save", "cancel")]
        if self.choose(title, options, preview=(preview.before, preview.after)) == 0:
            preview.apply()
            self.saved_notice("applied", target)

    def restore(self):
        all_entries = theme.history()
        if not all_entries:
            self.notice(self.text("empty"))
            return
        paths = {entry["path"] for entry in all_entries}
        targets = [target for target in adapters.discover() if str(target.path) in paths]
        if not targets:
            self.notice(self.text("empty"))
            return
        if len(targets) == 1:
            active = targets[0]
        else:
            options = [(self.text(target.label), ()) for target in targets]
            choice = self.choose(self.text("history"), options)
            if choice is None:
                return
            active = targets[choice]
        entries = [entry for entry in all_entries if entry["path"] == str(active.path)]
        latest = theme.snapshot(entries[-1])
        targets = [(entry, False) for entry in reversed(entries)] + [(entries[0], True)]
        options = []
        for record, original in targets:
            timestamp = record["at"]
            date = (datetime.fromisoformat(timestamp).astimezone().strftime("%Y-%m-%d %H:%M")
                    if timestamp else self.text("unknown_date"))
            edit = theme.snapshot(record)
            label = self.text("original") if original else f"#{record['id']}  {date}"
            options.append((label, active.colors(edit.before if original else edit.after)))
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
        colors = active.colors(preview.before), active.colors(preview.after)
        if self.choose(self.text("history"), options, preview=colors) == 0:
            theme.rollback(target["id"], before=original, preview=preview)
            self.saved_notice("restored", active)

    def saved_notice(self, message: str, target: Adapter):
        messages = [self.text(message)]
        if target.reload_hint:
            messages.append(self.text(target.reload_hint))
        self.notice(*messages)

    def change_language(self):
        languages = self.translations.languages()
        choices = ["system", *languages]
        options = [(self.text("system_language"), ())]
        options.extend((name, ()) for name in languages.values())
        selected = choices.index(self.translations.preference)
        choice = self.choose(self.text("language"), options, selected=selected)
        if choice is not None:
            self.translations.select(choices[choice])

    def offer_update(self) -> bool:
        revision = self.update.available
        installed = self.update.installed
        if not revision or not installed:
            return False
        title = f"{self.text('update_available')} · {installed[:7]} → {revision[:7]}"
        options = [(self.text(key), ()) for key in ("update_install", "cancel")]
        if self.choose(title, options, selected=1) != 0:
            return False
        self.start_screen(self.text("update_working"))
        self.screen.refresh()
        try:
            updates.install_update(revision, installed)
        except (OSError, ValueError, subprocess.SubprocessError):
            self.notice(self.text("update_failed"))
            return False
        return True

    def run(self) -> bool:
        actions = (self.change_color, self.theme_catalog, self.restore, self.change_language)
        selected = 0
        while True:
            options = [(self.text(key), ()) for key in ("edit", "catalog", "history", "language", "exit")]
            choice = self.choose(self.text("main"), options, selected=selected, home=True)
            if choice is None:
                return False
            if choice >= len(actions):
                if choice != len(actions) or not self.update.available:
                    return False
                if self.offer_update():
                    return True
                selected = choice
                continue
            selected = choice
            try:
                actions[choice]()
            except (OSError, ValueError, sqlite3.Error) as error:
                self.error(error)


def run() -> int:
    translations = i18n.Translations()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print(translations.text("terminal"), file=sys.stderr)
        return 1
    archive = Path(sys.argv[0]).resolve()
    update = updates.UpdateCheck(updates.archive_revision(archive))
    try:
        if locale.nl_langinfo(locale.CODESET) in ("ANSI_X3.4-1968", "US-ASCII"):
            try:
                locale.setlocale(locale.LC_CTYPE, "C.UTF-8")
            except locale.Error:
                pass
        curses.set_escdelay(50)
        restart = curses.wrapper(lambda screen: Menu(screen, translations, update).run())
    except KeyboardInterrupt:
        return 0
    except curses.error as error:
        print(f'{translations.text("terminal")} ({error})', file=sys.stderr)
        return 1
    finally:
        update.close()
    if restart:
        os.execv(sys.executable, [sys.executable, str(archive), "--interactive"])
    return 0
