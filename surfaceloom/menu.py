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
from .tui import View

HOME_ITEMS = (("edit", "◈"), ("catalog", "▦"), ("history", "◷"),
              ("language", "◎"), ("exit", "↪"))


CONFIRM_KEYS = ("\n", "\r", curses.KEY_ENTER, curses.KEY_RIGHT)
BACK_KEYS = ("\x1b", curses.KEY_LEFT)


class Menu:
    def __init__(self, screen, translations: i18n.Translations, update: updates.UpdateCheck):
        self.screen = screen
        self.translations = translations
        self.update = update
        self.view = View(screen)

    def text(self, key: str) -> str:
        return self.translations.text(key)

    def choose(self, title, options, *, preview=None, selected=0, home=False):
        first = 0
        moved = False
        has_update = False
        update_index = len(options)
        while True:
            if home:
                self.update.poll()
                if self.update.available and not has_update:
                    has_update = True
                    if not moved and selected == 0:
                        selected = update_index

            items = [(index, label, colors, HOME_ITEMS[index][1] if home else "·")
                     for index, (label, colors) in enumerate(options)]
            if has_update:
                items.insert(0, (update_index, self.text("update_available"), (), "↑"))
            cursor = next(index for index, item in enumerate(items) if item[0] == selected)

            self.view.start(title)
            row = self.view.top
            if preview is not None and self.view.bottom - row >= 3:
                self.view.put(row, 0, self.text("previous"), "muted")
                self.view.swatches(row, 12, preview[0])
                self.view.put(row + 1, 0, self.text("next"), "heading")
                self.view.swatches(row + 1, 12, preview[1])
                row += 3 if self.view.bottom - row >= 5 else 2
            space = self.view.bottom - row
            stride = 2 if home and space >= 2 * len(items) - 1 else 1
            visible = max(0, (space + stride - 1) // stride)
            if visible:
                first = min(max(first, cursor - visible + 1), cursor, max(0, len(items) - visible))
                for offset, (index, label, colors, icon) in enumerate(items[first:first + visible]):
                    self.view.option(row + offset * stride, label, colors, icon=icon,
                                     selected=index == selected, update=index == update_index)
            else:
                self.view.put(1, 0, items[cursor][1], "selected")
            self.view.footer(self.text("navigate_home" if home else "navigate"))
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
                selected = items[(cursor - 1) % len(items)][0]
                moved = True
            elif key in (curses.KEY_DOWN, "j"):
                selected = items[(cursor + 1) % len(items)][0]
                moved = True
            elif key in CONFIRM_KEYS:
                if not (home and key == curses.KEY_RIGHT and selected == len(options) - 1):
                    return selected
            elif key == "\x1b" or (not home and key in BACK_KEYS):
                return None

    def notice(self, *messages):
        while True:
            self.view.start(messages[0])
            row = self.view.top
            for message in messages[1:]:
                for line in wrap(message, width=max(1, self.view.width)):
                    if row < self.view.bottom:
                        self.view.put(row, 0, line)
                    row += 1
            self.view.footer(self.text("dismiss"))
            self.screen.refresh()
            if self.screen.get_wch() in CONFIRM_KEYS + BACK_KEYS:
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
            self.view.start(title)
            row = min(self.view.top, max(1, self.view.bottom - 1))
            self.view.put(row, 0, f" {color}▏ ", "selected")
            if row + 2 < self.view.bottom:
                self.view.put(row + 1, 0, self.text("invalid_color" if invalid else "color"), "muted")
                self.view.put(row + 2, 0, self.text("previous"), "muted")
                self.view.swatches(row + 2, 12, current)
            self.view.footer(self.text("edit_hint"))
            self.screen.refresh()
            key = self.screen.get_wch()
            if key in BACK_KEYS:
                return
            if key in CONFIRM_KEYS:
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
        self.view.start(self.text("update_working"))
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
            options = [(self.text(key), ()) for key, _ in HOME_ITEMS]
            choice = self.choose(self.text("main"), options, selected=selected, home=True)
            if choice is None:
                return False
            if choice == len(options):
                if self.offer_update():
                    return True
                selected = choice
                continue
            if choice == len(actions):
                return False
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
