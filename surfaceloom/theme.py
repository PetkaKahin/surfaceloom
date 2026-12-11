"""Profile validation and reversible file edits shared by front ends."""

import base64
import fcntl
import json
import os
import sqlite3
import stat
import tempfile
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import unified_diff
from pathlib import Path


@dataclass(frozen=True)
class Edit:
    path: Path
    before: bytes | None
    after: bytes | None


def xdg_home(variable: str, fallback: str) -> Path:
    path = Path(os.environ.get(variable, ""))
    return path if path.is_absolute() else Path.home() / fallback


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


def read_scheme(path: Path) -> bytes | None:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError(f"Expected a regular theme file: {path}")
    return path.read_bytes()


def replace_scheme(path: Path, expected: bytes | None, content: bytes | None) -> None:
    if read_scheme(path) != expected:
        raise ValueError(f"Theme file changed since it was read: {path}")
    metadata = path.parent.stat() if expected is None else path.lstat()
    if metadata.st_uid != os.getuid():
        raise ValueError(f"Expected a user-owned theme file: {path}")
    if content is None:
        path.unlink()
        sync_directory(path.parent)
    else:
        mode = 0o600 if expected is None else stat.S_IMODE(metadata.st_mode)
        replace_file(path, content, mode)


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
    if version == 2:
        return
    if version == 0:
        import_legacy_journal(database, legacy)
        version = 1
    if version == 1:
        with database:
            database.execute("BEGIN IMMEDIATE")
            database.execute("ALTER TABLE changes ADD COLUMN before_exists INTEGER NOT NULL DEFAULT 1")
            database.execute("ALTER TABLE changes ADD COLUMN after_exists INTEGER NOT NULL DEFAULT 1")
            database.execute("PRAGMA user_version = 2")
        return
    raise ValueError(f"Unsupported history database version: {version}")


def import_legacy_journal(database: sqlite3.Connection, legacy: Path) -> None:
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
                current = read_scheme(edit.path)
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
    return Edit(
        Path(record["path"]),
        record["before"] if record["before_exists"] else None,
        record["after"] if record["after_exists"] else None,
    )


def commit(database: sqlite3.Connection, edit: Edit, action: str, target: int | None = None) -> bool:
    if read_scheme(edit.path) != edit.before:
        raise ValueError(f"Theme file changed since it was read: {edit.path}")
    if edit.before == edit.after:
        return False

    record = {
        "id": None,
        "action": action,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "path": str(edit.path),
        "diff": "\n".join(unified_diff(
            (edit.before or b"").decode("utf-8").splitlines(),
            (edit.after or b"").decode("utf-8").splitlines(),
            fromfile="before", tofile="after", lineterm="",
        )),
        "before": edit.before or b"",
        "after": edit.after or b"",
        "target": target,
        "pending": 1,
    }
    with database:
        entry_id = database.execute(INSERT_CHANGE, record).lastrowid
        database.execute(
            "UPDATE changes SET before_exists = ?, after_exists = ? WHERE id = ?",
            (edit.before is not None, edit.after is not None, entry_id),
        )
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
    version: int | None = None, *, before: bool = False, preview: Edit | None = None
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
            "SELECT * FROM changes WHERE path = ? ORDER BY id DESC LIMIT 1",
            (record["path"],),
        ).fetchone()
        restored = selected.before if version is None or before else selected.after
        edit = Edit(selected.path, snapshot(latest).after, restored)
        if preview is not None and edit != preview:
            raise ValueError(f"Theme file changed since it was read: {selected.path}")
        commit(database, edit, "rollback", record["id"])
        return edit
