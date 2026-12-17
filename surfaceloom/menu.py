"""Interactive entry point. The database is closed while waiting for input."""

import curses
import locale
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, wait
from queue import Empty, SimpleQueue
from datetime import datetime
from pathlib import Path
from textwrap import wrap

from . import adapters, catalog, editor, i18n, theme, updates
from .adapters import hyprglass
from .adapters.hyprland import HyprlandAdapter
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

    def read_key(self, *, watch_updates=False):
        previous = self.update.available
        while True:
            self.update.poll()
            if watch_updates and self.update.available != previous:
                return None
            timeout = self.update.wait_ms()
            self.screen.timeout(timeout)
            try:
                return self.screen.get_wch()
            except curses.error:
                if timeout == -1:
                    raise

    def choose(self, title, options, *, preview=None, selected=0, home=False, detail=None,
               show_codes=True, descriptions=()):
        first = 0
        moved = False
        has_update = False
        update_index = len(options)
        while True:
            if home:
                self.update.poll()
                available = self.update.available is not None
                if available and not has_update and not moved and selected == 0:
                    selected = update_index
                elif not available and selected == update_index:
                    selected = 0
                has_update = available

            items = [(index, label, colors, HOME_ITEMS[index][1] if home else "·")
                     for index, (label, colors) in enumerate(options)]
            if has_update:
                items.insert(0, (update_index, self.text("update_available"), (), "↑"))
            cursor = next(index for index, item in enumerate(items) if item[0] == selected)

            self.view.start(title)
            row = self.view.top
            if preview is not None and self.view.bottom - row >= 3:
                self.view.put(row, 0, self.text("previous"), "muted")
                self.view.swatches(row, 12, preview[0], show_codes=show_codes)
                self.view.put(row + 1, 0, self.text("next"), "heading")
                self.view.swatches(row + 1, 12, preview[1], show_codes=show_codes)
                row += 3 if self.view.bottom - row >= 5 else 2
            if detail and self.view.bottom - row >= 3:
                self.view.put(row, 0, detail, "muted")
                row += 2
            space = self.view.bottom - row
            if descriptions and space >= 2:
                lines = wrap(descriptions[selected], width=self.view.width)
                lines = lines[:min(3, space - 1)]
                for offset, line in enumerate(lines, start=self.view.bottom - len(lines)):
                    self.view.put(offset, 0, line, "muted")
                space -= len(lines) + (space > len(lines) + 1)
            if home and space >= len(items) + 2:
                hint = "update_detail" if selected == update_index else f"{HOME_ITEMS[selected][0]}_detail"
                self.view.put(self.view.bottom - 1, 0, self.text(hint), "muted")
                space -= 2
            stride = 2 if home and space >= 2 * len(items) - 1 else 1
            visible = max(0, (space + stride - 1) // stride)
            if visible:
                first = min(max(first, cursor - visible + 1), cursor, max(0, len(items) - visible))
                for offset, (index, label, colors, icon) in enumerate(items[first:first + visible]):
                    self.view.option(row + offset * stride, label, colors, icon=icon,
                                     selected=index == selected, update=index == update_index,
                                     show_codes=show_codes)
            else:
                self.view.put(1, 0, items[cursor][1], "selected")
            self.view.footer(self.text("navigate_home" if home else "navigate"))
            self.screen.refresh()
            key = self.read_key(watch_updates=home)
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
            if self.read_key() in CONFIRM_KEYS + BACK_KEYS:
                return

    def error(self, error):
        detail = str(error)
        if detail.startswith(("Theme file changed", "Unfinished change conflicts")):
            self.notice(self.text("conflict"))
        else:
            self.notice(self.text("error"), detail)

    def change_color(self):
        targets = tuple(target for target in adapters.discover() if target.fields)
        if not targets:
            self.notice(self.text("no_surfaces"))
            return
        if len(targets) > 1:
            option = self.choose(self.text("edit"), [(self.text(target.label), ()) for target in targets])
            if option is None:
                return
            target = targets[option]
        else:
            target = targets[0]
        content = theme.read_scheme(target.path)
        options = [(self.text(field), target.colors(content, field)) for field in target.fields]
        choice = self.choose(self.text(target.label), options)
        if choice is None:
            return
        field = target.fields[choice]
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
            key = self.read_key()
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
        language = self.translations.active_language()
        descriptions = tuple(item.descriptions.get(language, item.descriptions.get("en", "")) for item in themes)
        selected = 0
        while True:
            options = [(item.name, tuple(dict.fromkeys(item.colors.values()))) for item in themes]
            choice = self.choose(self.text("catalog"), options, selected=selected, show_codes=False,
                                 descriptions=descriptions)
            if choice is None:
                return
            selected = choice
            item = themes[choice]
            available = adapters.discover()
            compositor = next((a for a in available if isinstance(a, HyprlandAdapter)), None)
            glass_opacity = item.appearance.get("window-acrylic-opacity")
            secondary = item.appearance.get("glass-secondary-opacity", glass_opacity)
            blur = item.appearance.get("glass-blur")
            if compositor and glass_opacity is not None:
                saved = compositor.saved_glass_opacity()
                if saved is not None:
                    glass_opacity = saved
                    secondary = compositor.saved_glass_opacity(secondary=True)
                saved_blur = compositor.saved_glass_blur()
                if saved_blur is not None:
                    blur = saved_blur
            while True:
                if glass_opacity is not None:
                    item = themes[selected].with_glass(glass_opacity, secondary, blur)
                preview = editor.plan_catalog_theme(available, item)
                if not preview.supported:
                    self.notice(self.text("no_surfaces"))
                    break
                options = [(self.text("apply_theme"), ())]
                glass_options = []
                if glass_opacity is not None:
                    glass_options.extend((("glass_primary", round(100 * (1 - glass_opacity))),
                                          ("glass_secondary", round(100 * (1 - secondary)))))
                    if blur is not None:
                        glass_options.append(("glass_blur", blur))
                options.extend((self.text(key).format(value=value), ()) for key, value in glass_options)
                options.append((self.text("cancel"), ()))
                swatches = (preview.before, preview.after) if preview.before or preview.after else None
                action = self.choose(item.name, options, preview=swatches, show_codes=False)
                if action is not None and 1 <= action <= len(glass_options):
                    key, percent = glass_options[action - 1]
                    is_blur = key == "glass_blur"
                    levels = list(range(0, 101, 5))
                    choice = self.choose(self.text("glass_choose_blur" if is_blur else "glass_choose_transparency"),
                                         [(f"{level}%", ()) for level in levels],
                                         selected=min(range(len(levels)), key=lambda i: abs(levels[i] - percent)),
                                         detail=self.text("glass_blur_help" if is_blur else "glass_transparency_help"))
                    if choice is not None:
                        if is_blur:
                            blur = levels[choice]
                        elif key == "glass_primary":
                            glass_opacity = round(1 - levels[choice] / 100, 2)
                        else:
                            secondary = round(1 - levels[choice] / 100, 2)
                    continue
                if action != 0:
                    break
                plugin = compositor.plugin_path if compositor and glass_opacity is not None else None
                build_glass = plugin is not None and not plugin.is_file()
                build_hint = ()
                if build_glass:
                    try:
                        self.prepare_glass(plugin)
                    except (OSError, ValueError, subprocess.SubprocessError):
                        build_hint = ("glass_fallback",)
                theme.apply_theme(preview.edits, item.name)
                changed = preview.targets
                if compositor and compositor not in changed:
                    changed = (*changed, compositor)
                hints = (*build_hint, *editor.refresh(changed))
                if compositor and not compositor.verify_active(item.appearance):
                    self.notice(self.text("glass_reload_failed"))
                    break
                self.applied_theme(self.text("theme_applied").format(name=item.name),
                                   glass_opacity if not hints else None,
                                   *(self.text(hint) for hint in hints))
                break

    def prepare_glass(self, plugin: Path):
        stages = SimpleQueue()
        start = time.monotonic()
        stage = "glass_download"
        frame = 0
        with ThreadPoolExecutor(max_workers=1) as worker:
            task = worker.submit(hyprglass.prepare, plugin, stages.put)
            while not task.done():
                try:
                    while True:
                        stage = stages.get_nowait()
                except Empty:
                    pass
                elapsed = int(time.monotonic() - start)
                self.view.start(self.text("glass_build"))
                spinner = "◐◓◑◒"[frame % 4]
                self.view.put(self.view.top, 0, f"{spinner}  {self.text(stage)}  {elapsed // 60}:{elapsed % 60:02}")
                self.screen.refresh()
                frame += 1
                wait((task,), timeout=0.15)
            task.result()

    def applied_theme(self, title, glass_opacity, *messages):
        if glass_opacity is None or not shutil.which("ghostty"):
            self.notice(title, *messages)
            return
        options = [(self.text(key), ()) for key in ("glass_preview", "back_to_catalog")]
        if self.choose(title, options, detail=self.text("glass_preview_hint")) == 0:
            subprocess.Popen(
                ["ghostty", "--gtk-single-instance=false", "--config-default-files=false",
                 "--class=org.surfaceloom.Glass", "--background=16181d",
                 f"--background-opacity={glass_opacity:g}", "--background-blur=true",
                 "--window-decoration=none", "--title=SurfaceLoom"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True,
            )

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
        batches = [entry for entry in all_entries if entry["batch_id"] == entry["id"]]
        options = [(self.text(target.label), ()) for target in targets]
        if batches:
            options.insert(0, (self.text("theme_history"), ()))
        options.append((self.text("restore_initial"), ()))
        choice = self.choose(self.text("history"), options)
        if choice is None:
            return
        if choice == len(options) - 1:
            self.restore_initial(all_entries)
            return
        if batches and choice == 0:
            self.restore_theme(all_entries, batches, targets)
            return
        active = targets[choice - bool(batches)]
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

    def restore_theme(self, entries, batches, targets):
        active = {target.path: target for target in targets}
        first_applies = {}
        for record in batches:
            if record["action"] == "apply":
                first_applies.setdefault(record["theme_name"], record["id"])
        originals = set(first_applies.values())
        batches = sorted(batches, key=lambda record: (record["id"] not in originals, -record["id"]))
        options = []
        for record in batches:
            if record["action"] == "rollback" and record["theme_name"] == theme.INITIAL_SETTINGS:
                key = "before_restore_initial"
            else:
                key = "before_first_theme_apply" if record["id"] in originals else f"before_theme_{record['action']}"
            label = self.text(key).format(name=record["theme_name"])
            stamp = datetime.fromisoformat(record["at"]).astimezone().strftime("%Y-%m-%d %H:%M")
            options.append((f"{label} · {stamp}", ()))
        options.append((self.text("restore_initial"), ()))
        choice = self.choose(self.text("theme_history"), options)
        if choice is None:
            return
        if choice == len(batches):
            self.restore_initial(entries)
            return
        batch = batches[choice]
        edits = theme.theme_rollback_plan(batch["id"], entries)
        if all(edit.before == edit.after for edit in edits):
            self.notice(self.text("theme_already_restored"))
            return
        before = []
        after = []
        for edit in edits:
            target = adapters.for_snapshot(edit, active)
            if target:
                before.extend(target.colors(edit.before))
                after.extend(target.colors(edit.after))
        options = [(self.text(key), ()) for key in ("restore", "cancel")]
        colors = tuple(dict.fromkeys(before)), tuple(dict.fromkeys(after))
        if self.choose(batch["theme_name"], options, preview=colors) == 0:
            theme.rollback_theme(batch["id"], edits)
            self.notice(self.text("theme_restored"), *(self.text(hint) for hint in editor.refresh_restored(edits)))

    def restore_initial(self, entries):
        edits = theme.initial_rollback_plan(entries)
        if not edits:
            self.notice(self.text("theme_already_restored"))
            return
        options = [(self.text(key), ()) for key in ("restore", "cancel")]
        detail = self.text("restore_initial_detail")
        if self.choose(self.text("restore_initial"), options, selected=1, detail=detail) == 0:
            theme.rollback_initial(edits)
            self.notice(self.text("theme_restored"), *(self.text(hint) for hint in editor.refresh_restored(edits)))

    def saved_notice(self, message: str, target: Adapter):
        messages = [self.text(message)]
        messages.extend(self.text(hint) for hint in editor.refresh((target,)))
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
