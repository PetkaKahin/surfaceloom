"""Check and install the official GitHub build while SurfaceLoom is open."""

import math
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

UPSTREAM = "https://github.com/PetkaKahin/surfaceloom.git"
REF = "refs/heads/main"
REVISION_FILE = "surfaceloom-build-revision"
SHA = re.compile(r"[0-9a-f]{40}")
CHECK_INTERVAL = 30


def git_environment():
    return dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")


def git(*args: str, cwd: Path, timeout: int = 10) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, env=git_environment(), check=True,
        capture_output=True, text=True, timeout=timeout,
    ).stdout.strip()


def checkout_revision(path: Path) -> str | None:
    try:
        origin = git("config", "--get", "remote.origin.url", cwd=path)
        official = {
            "https://github.com/petkakahin/surfaceloom",
            "git@github.com:petkakahin/surfaceloom",
            "ssh://git@github.com/petkakahin/surfaceloom",
        }
        if origin.lower().rstrip("/").removesuffix(".git") not in official:
            return None
        git("diff", "--quiet", "HEAD", "--", cwd=path)
        revision = git("rev-parse", "HEAD", cwd=path)
        return revision if SHA.fullmatch(revision) else None
    except (OSError, subprocess.SubprocessError):
        return None


def archive_revision(path: Path) -> str | None:
    try:
        with zipfile.ZipFile(path) as archive:
            revision = archive.read(REVISION_FILE).decode("ascii").strip()
        return revision if SHA.fullmatch(revision) else None
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return None


class UpdateCheck:
    def __init__(self, installed: str | None):
        self.installed = installed
        self.available = None
        self.process = None
        self.next_check = time.monotonic() if installed is not None else None
        self.poll()

    def start(self, now: float) -> None:
        self.next_check = now + CHECK_INTERVAL
        try:
            self.process = subprocess.Popen(
                ["git", "ls-remote", "--exit-code", UPSTREAM, REF],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                env=git_environment(), text=True, start_new_session=True,
            )
            self.deadline = now + 5
        except OSError:
            pass

    @property
    def pending(self) -> bool:
        return self.process is not None

    def wait_ms(self) -> int:
        if self.pending:
            return 200
        if self.next_check is None:
            return -1
        return max(1, math.ceil((self.next_check - time.monotonic()) * 1000))

    def poll(self) -> None:
        now = time.monotonic()
        process = self.process
        if process is not None:
            if process.poll() is not None:
                self.process = None
                output, _ = process.communicate()
                revision, _, ref = output.strip().partition("\t")
                if process.returncode == 0 and ref == REF and SHA.fullmatch(revision):
                    self.available = revision if revision != self.installed else None
            elif now >= self.deadline:
                self.stop_process()
        if self.process is None and self.next_check is not None and now >= self.next_check:
            self.start(now)

    def stop_process(self) -> None:
        if self.process is not None:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.process.communicate()
            self.process = None

    def close(self) -> None:
        self.next_check = None
        self.stop_process()


def install_update(revision: str, installed: str) -> None:
    if not SHA.fullmatch(revision) or not SHA.fullmatch(installed):
        raise ValueError("Invalid update revision.")
    with tempfile.TemporaryDirectory(prefix="surfaceloom-update-") as directory:
        checkout = Path(directory)
        git("init", "--quiet", cwd=checkout)
        git("remote", "add", "origin", UPSTREAM, cwd=checkout)
        git("fetch", "--quiet", "--depth=1", "origin", revision, cwd=checkout, timeout=60)
        git("checkout", "--quiet", "--detach", "FETCH_HEAD", cwd=checkout)
        if checkout_revision(checkout) != revision:
            raise ValueError("Downloaded commit does not match the offered update.")
        subprocess.run(
            [sys.executable, "-B", str(checkout / "install.py"), "--expected-revision", installed],
            cwd=checkout, check=True, capture_output=True, text=True, timeout=30,
        )
