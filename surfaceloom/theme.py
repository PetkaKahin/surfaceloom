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
    if version == 3:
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
        version = 2
    if version == 2:
        with database:
            database.execute("BEGIN IMMEDIATE")
            database.execute("ALTER TABLE changes ADD COLUMN batch_id INTEGER")
            database.execute("ALTER TABLE changes ADD COLUMN theme_name TEXT")
            database.execute("PRAGMA user_version = 3")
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
            recover_pending(database)
            yield database


def snapshot(record) -> Edit:
    return Edit(
        Path(record["path"]),
        record["before"] if record["before_exists"] else None,
        record["after"] if record["after_exists"] else None,
    )


def recover_pending(database: sqlite3.Connection, *, revert: bool = False) -> None:
    pending = tuple(database.execute("SELECT * FROM changes WHERE pending = 1 ORDER BY id"))
    if not pending:
        return
    snapshots = tuple(snapshot(row) for row in pending)
    written = []
    conflicts = []
    for edit in snapshots:
        current = read_scheme(edit.path)
        if current == edit.after:
            written.append(edit)
        elif current != edit.before:
            conflicts.append(edit.path)
    with database:
        if not revert and len(written) == len(snapshots):
            for edit in written:
                sync_directory(edit.path.parent)
            database.execute("UPDATE changes SET pending = 0 WHERE pending = 1")
        else:
            for edit in reversed(written):
                replace_scheme(edit.path, edit.after, edit.before)
            if conflicts:
                raise ValueError(f"Unfinished change conflicts with current contents: {conflicts[0]}")
            database.execute("DELETE FROM changes WHERE pending = 1")


def log_edit(database: sqlite3.Connection, edit: Edit, action: str,
             target: int | None, timestamp: str) -> int:
    record = {
        "id": None,
        "action": action,
        "at": timestamp,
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
    entry_id = database.execute(INSERT_CHANGE, record).lastrowid
    database.execute(
        "UPDATE changes SET before_exists = ?, after_exists = ? WHERE id = ?",
        (edit.before is not None, edit.after is not None, entry_id),
    )
    return entry_id


def commit_edits(database: sqlite3.Connection, edits: tuple[Edit, ...], action: str,
                 target: int | None = None, name: str | None = None) -> bool:
    if len({edit.path for edit in edits}) != len(edits):
        raise ValueError("A theme plan must contain only one edit per file")
    for edit in edits:
        if read_scheme(edit.path) != edit.before:
            raise ValueError(f"Theme file changed since it was read: {edit.path}")
    changes = tuple(edit for edit in edits if edit.before != edit.after)
    if not changes:
        return False

    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with database:
        ids = [log_edit(database, edit, action, target, timestamp) for edit in changes]
        if name is not None:
            database.executemany("UPDATE changes SET batch_id = ?, theme_name = ? WHERE id = ?",
                                 [(ids[0], name, entry_id) for entry_id in ids])
    try:
        for edit in changes:
            replace_scheme(edit.path, edit.before, edit.after)
    except (OSError, ValueError):
        if name is not None:
            recover_pending(database, revert=True)
        raise
    with database:
        database.execute("UPDATE changes SET pending = 0 WHERE pending = 1")
    return True


def apply_theme(edits: tuple[Edit, ...], name: str) -> bool:
    with locked_history() as database:
        return commit_edits(database, edits, "apply", name=name)


def apply(edit: Edit) -> bool:
    with locked_history() as database:
        return commit_edits(database, (edit,), "apply")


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
        commit_edits(database, (edit,), "rollback", record["id"])
        return edit


def theme_rollback_plan(
    version: int, entries: tuple[sqlite3.Row, ...], *, before: bool = True
) -> tuple[Edit, ...]:
    batch = [row for row in entries if row["batch_id"] == version]
    if not batch:
        return ()

    destinations = {
        row["path"]: snapshot(row).before if before else snapshot(row).after for row in batch
    }
    batch_paths = set(destinations)
    if batch[0]["action"] == "apply":
        # A reapply can introduce components the selected version did not edit.
        # Restore those files to their state before their first subsequent change.
        later = [row for row in entries if row["id"] > batch[-1]["id"]]
        paths = {row["path"] for row in later
                 if row["action"] == "apply" and row["theme_name"] == batch[0]["theme_name"]}
        for row in later:
            if row["path"] in paths and row["path"] not in destinations:
                destinations[row["path"]] = snapshot(row).before

    latest = {row["path"]: snapshot(row).after for row in entries}
    return tuple(Edit(Path(path), latest[path], content) for path, content in destinations.items()
                 if path in batch_paths or latest[path] != content)


def rollback_theme(version: int, preview: tuple[Edit, ...], *, before: bool = True) -> bool:
    with locked_history() as database:
        entries = tuple(database.execute("SELECT * FROM changes ORDER BY id"))
        edits = theme_rollback_plan(version, entries, before=before)
        if edits != preview or not edits:
            raise ValueError("Theme history changed while it was being previewed")
        name = next(row["theme_name"] for row in entries if row["batch_id"] == version)
        return commit_edits(database, edits, "rollback", version, name)


INITIAL_SETTINGS = "Initial settings"


def initial_rollback_plan(entries: tuple[sqlite3.Row, ...]) -> tuple[Edit, ...]:
    originals = {}
    latest = {}
    for row in entries:
        edit = snapshot(row)
        originals.setdefault(edit.path, edit.before)
        latest[edit.path] = edit.after

    edits = []
    for path, original in originals.items():
        current = read_scheme(path)
        if current == original:
            continue
        if current != latest[path]:
            raise ValueError(f"Theme file changed outside SurfaceLoom: {path}")
        edits.append(Edit(path, current, original))
    return tuple(edits)


def rollback_initial(preview: tuple[Edit, ...]) -> bool:
    with locked_history() as database:
        entries = tuple(database.execute("SELECT * FROM changes ORDER BY id"))
        edits = initial_rollback_plan(entries)
        if edits != preview:
            raise ValueError("Theme history changed while it was being previewed")
        return commit_edits(database, edits, "rollback", name=INITIAL_SETTINGS)
