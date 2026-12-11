"""Profile validation and reversible file edits shared by front ends."""

import base64
import fcntl
import json
import os
import re
import sqlite3
import stat
import tempfile
import tomllib
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import unified_diff
from pathlib import Path


@dataclass(frozen=True)
class Edit:
    path: Path
    before: bytes
    after: bytes


def xdg_home(variable: str, fallback: str) -> Path:
    path = Path(os.environ.get(variable, ""))
    return path if path.is_absolute() else Path.home() / fallback


def read_selection(profile: Path) -> str:
    with profile.open("rb") as stream:
        data = tomllib.load(stream)
    version = data.get("version")
    if type(version) is not int or version != 1:
        raise ValueError("version must be 1")
    if data.keys() != {"version", "selection"}:
        raise ValueError("Expected only version and [selection]")
    selection = data["selection"]
    if not isinstance(selection, dict) or selection.keys() != {"background"}:
        raise ValueError("[selection] must contain only background")
    color = selection["background"]
    if not isinstance(color, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", color):
        raise ValueError("selection.background must be a #RRGGBB color")
    return color


def sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def replace_file(path: Path, content: bytes, mode: int) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
            stream.close()
            os.replace(temporary, path)
            sync_directory(path.parent)
        finally:
            temporary.unlink(missing_ok=True)


def replace_scheme(path: Path, expected: bytes, content: bytes) -> None:
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid():
        raise ValueError(f"Expected a regular user-owned color scheme: {path}")
    if path.read_bytes() != expected:
        raise ValueError(f"Color scheme changed since it was read: {path}")
    replace_file(path, content, stat.S_IMODE(metadata.st_mode))


SCHEMA = """
CREATE TABLE changes (
    id INTEGER PRIMARY KEY,
    action TEXT NOT NULL CHECK (action IN ('apply', 'rollback')),
    at TEXT,
    path TEXT NOT NULL,
    before BLOB NOT NULL,
    after BLOB NOT NULL,
    diff TEXT NOT NULL,
    target INTEGER,
    pending INTEGER NOT NULL CHECK (pending IN (0, 1))
)
"""

INSERT_CHANGE = """
INSERT INTO changes (id, action, at, path, before, after, diff, target, pending)
VALUES (:id, :action, :at, :path, :before, :after, :diff, :target, :pending)
"""


def state_directory() -> Path:
    return xdg_home("XDG_STATE_HOME", ".local/state") / "surfaceloom"


def migrate_journal(database: sqlite3.Connection, legacy: Path) -> None:
    version = database.execute("PRAGMA user_version").fetchone()[0]
    if version == 1:
        return
    if version != 0:
        raise ValueError(f"Unsupported history database version: {version}")

    state = json.loads(legacy.read_bytes()) if legacy.exists() else {}
    entries = state.get("entries", [])
    if last := state.get("last"):
        entries.append(dict(last, id=1, action="apply", at=None))
    if pending := state.get("pending"):
        entries.append({
            "id": len(entries) + 1, "action": "apply", "at": None,
            **pending, "pending": 1,
        })

    with database:
        database.execute("BEGIN IMMEDIATE")
        database.execute(SCHEMA)
        for entry in entries:
            values = dict(entry, before=base64.b64decode(entry["before"]),
                          after=base64.b64decode(entry["after"]))
            values.update(diff="\n".join(entry.get("diff", [])),
                          target=entry.get("target"), pending=entry.get("pending", 0))
            database.execute(INSERT_CHANGE, values)
        database.execute("PRAGMA user_version = 1")


@contextmanager
def locked_history():
    directory = state_directory()
    if not directory.is_dir():
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        for parent in (directory.parent, directory.parent.parent):
            sync_directory(parent)
    with (directory / "lock").open("a") as lock:
        # Keep cooperating processes serialized across the database and palette writes.
        fcntl.flock(lock, fcntl.LOCK_EX)
        database_path = directory / "history.sqlite3"
        with closing(sqlite3.connect(database_path)) as database:
            database.row_factory = sqlite3.Row
            database.execute("PRAGMA journal_mode = DELETE")
            database.execute("PRAGMA synchronous = EXTRA")
            migrate_journal(database, directory / "journal.json")
            pending = database.execute("SELECT * FROM changes WHERE pending = 1").fetchone()
            if pending is not None:
                edit = snapshot(pending)
                current = edit.path.read_bytes()
                with database:
                    if current == edit.after:
                        # The rename may have completed before its directory sync.
                        sync_directory(edit.path.parent)
                        database.execute("UPDATE changes SET pending = 0 WHERE id = ?", (pending["id"],))
                    elif current == edit.before:
                        database.execute("DELETE FROM changes WHERE id = ?", (pending["id"],))
                    else:
                        raise ValueError(f"Unfinished change conflicts with current contents: {edit.path}")
            yield database


def snapshot(record) -> Edit:
    return Edit(Path(record["path"]), record["before"], record["after"])


def commit(database: sqlite3.Connection, edit: Edit, action: str, target: int | None = None) -> bool:
    if edit.path.read_bytes() != edit.before:
        raise ValueError(f"Color scheme changed since it was read: {edit.path}")
    if edit.before == edit.after:
        return False

    record = {
        "id": None,
        "action": action,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "path": str(edit.path),
        "diff": "\n".join(unified_diff(
            edit.before.decode("utf-8").splitlines(),
            edit.after.decode("utf-8").splitlines(),
            fromfile="before", tofile="after", lineterm="",
        )),
        "before": edit.before,
        "after": edit.after,
        "target": target,
        "pending": 1,
    }
    with database:
        entry_id = database.execute(INSERT_CHANGE, record).lastrowid
    replace_scheme(edit.path, edit.before, edit.after)
    with database:
        database.execute("UPDATE changes SET pending = 0 WHERE id = ?", (entry_id,))
    return True


def apply(edit: Edit) -> bool:
    with locked_history() as database:
        return commit(database, edit, "apply")


def history() -> tuple[sqlite3.Row, ...]:
    with locked_history() as database:
        return tuple(database.execute("SELECT * FROM changes ORDER BY id"))


def rollback(
    version: int | None = None, *, before: bool = False, expected: bytes | None = None
) -> Edit:
    with locked_history() as database:
        if version is None:
            record = database.execute("SELECT * FROM changes ORDER BY id DESC LIMIT 1").fetchone()
            if record is None:
                raise ValueError("No previous changes to roll back")
        else:
            record = database.execute("SELECT * FROM changes WHERE id = ?", (version,)).fetchone()
            if record is None:
                raise ValueError(f"Unknown history entry: {version}")
        selected = snapshot(record)
        latest = database.execute(
            "SELECT after FROM changes WHERE path = ? ORDER BY id DESC LIMIT 1",
            (record["path"],),
        ).fetchone()
        if expected is not None and latest["after"] != expected:
            raise ValueError(f"Color scheme changed since it was read: {selected.path}")
        restored = selected.before if version is None or before else selected.after
        edit = Edit(selected.path, latest["after"], restored)
        commit(database, edit, "rollback", record["id"])
        return edit
