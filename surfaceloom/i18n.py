"""Load keyed UI translations with a system-language default."""

import json
import os
from importlib.resources import files

from . import theme


def system_locale() -> str:
    value = next((os.environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG")
                  if os.environ.get(key)), "en")
    return value.split(".", 1)[0].split("@", 1)[0].replace("-", "_").lower()


class Translations:
    def __init__(self):
        folder = files("surfaceloom").joinpath("locales")
        self.catalogs = {
            entry.name.removesuffix(".json").lower(): json.loads(entry.read_text(encoding="utf-8"))
            for entry in sorted(folder.iterdir(), key=lambda resource: resource.name)
            if entry.name.endswith(".json") and entry.is_file()
        }
        self.path = theme.state_directory() / "language"
        try:
            stored = self.path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            stored = "system"
        self.preference = stored if stored in self.catalogs else "system"

    def languages(self) -> dict[str, str]:
        return {code: catalog.get("language_name", code) for code, catalog in self.catalogs.items()}

    def active_language(self) -> str:
        code = self.preference
        if code == "system":
            locale = system_locale()
            code = locale if locale in self.catalogs else locale.partition("_")[0]
        return code if code in self.catalogs else "en"

    def text(self, key: str) -> str:
        return self.catalogs[self.active_language()].get(key, self.catalogs["en"][key])

    def select(self, preference: str) -> None:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        theme.replace_file(self.path, (preference + "\n").encode("utf-8"), 0o600)
        self.preference = preference
