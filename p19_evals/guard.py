"""Nothing here writes outside this project, not even by accident.

What it is: a check on every file this process opens for writing, renames,
deletes or creates. Allowed: this folder, data/p19_callbench and the
system's temporary folder.
Why it exists in a voice agent: this harness imports another project's code and
runs it. On 23 Dec 2026 a download script of this build failed to change folder
and wrote 892 MB into that project. A rule in a document didn't stop it. This does.
It covers Python code. A shell script needs `set -e` and absolute paths.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from p19_evals import DATA_DIR, PROJECT_DIR

WRITING = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
CHANGES = {"os.remove", "os.rmdir", "os.mkdir", "os.truncate", "shutil.rmtree"}
CHANGES_TWO = {"os.rename", "os.link", "os.symlink", "shutil.move", "shutil.copyfile"}
# Worked out once, before the hook: finding the temporary folder opens a file itself.
OURS, SHARED, PROJECT, TEMP = (Path(os.path.realpath(p)) for p in (DATA_DIR, DATA_DIR.parent, PROJECT_DIR, tempfile.gettempdir()))
_installed = False


class WrongFolder(PermissionError):
    """A write outside the allowed folders."""


def allowed(path) -> bool:
    """Links are followed first. In `data/` only our own folder is allowed, whether `data` is a link or a plain folder."""
    real = Path(os.path.realpath(os.fsdecode(path)))
    if real.is_relative_to(OURS) or real.is_relative_to("/dev"):
        return True
    return not real.is_relative_to(SHARED) and (real.is_relative_to(PROJECT) or real.is_relative_to(TEMP))


def safe(path) -> Path:
    if not allowed(path):
        raise WrongFolder(f"refused to write outside this project: {path}")
    return Path(path)


def _watch(event: str, args: tuple) -> None:
    if event == "open":
        path, _, flags = args
        if isinstance(path, (str, bytes, os.PathLike)) and isinstance(flags, int) and flags & WRITING:
            safe(path)
    elif event in CHANGES and isinstance(args[0], (str, bytes, os.PathLike)):
        safe(args[0])
    elif event in CHANGES_TWO:
        # A copy or a link may read from anywhere. A move also changes the place it leaves.
        for path in args[:2] if event in ("os.rename", "shutil.move") else args[1:2]:
            safe(path)
    elif event == "sqlite3.connect" and args[0] not in (":memory:", ""):
        safe(args[0])


def install() -> None:
    """Can't be undone inside a process, which is the point. Also stops .pyc files in other projects."""
    global _installed
    sys.dont_write_bytecode = True
    if not _installed:
        sys.addaudithook(_watch)
        _installed = True
