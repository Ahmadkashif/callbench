"""The only door to P18: which version is under test, and may I call it now?

What it is: a pin (a hash of every P18 source file and the commits of the repos
it needs), a "finished" flag, and a check of the shared timing window.
Why it exists in a voice agent: a pass rate belongs to one version of the agent.
Without a pin, a table can mix two versions and nobody would see it.
"""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

from p19_evals import DATA_DIR, PACKAGE_DIR, PROJECT_DIR

PROJECTS_DIR = PROJECT_DIR.parent
P18_REPO = PROJECTS_DIR / "p18-warmpass"
PACKAGE = "p18_phoneagent"
NEEDED_REPOS = {"p01-toneline": "p01_phoneline", "p03-cutcue": "p03_endpointer", "p10-nightdesk": "p10_clinicbrain", "p16-lockline": "p16_agent", "p17-takemark": "p17_turntaking"}
PIN_FILE = PACKAGE_DIR / "pin.json"
WINDOW_DIR = PROJECTS_DIR / ".quiet-window"
ME = "worker-1"
SOURCES = (".py", ".json", ".jsonl", ".yaml", ".md")     # what can change behaviour. outputs/ and tests/ are left out


class NotNow(SystemExit):
    """A reason not to call. Printed, and the exit code is 1."""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def _counts(inside: tuple[str, ...]) -> bool:
    return Path(inside[-1]).suffix in SOURCES and not {"outputs", "tests", "__pycache__"} & set(inside)


def source_hashes(repo: Path = P18_REPO, package: str = PACKAGE) -> dict[str, str]:
    """The files as they are on disk now, because that is what gets imported."""
    files = {p.relative_to(repo / package).parts: p for p in sorted((repo / package).rglob("*")) if p.is_file()}
    return {"/".join(inside): hashlib.sha256(p.read_bytes()).hexdigest() for inside, p in files.items() if _counts(inside)}


def committed_hashes(commit: str, repo: Path = P18_REPO, package: str = PACKAGE) -> dict[str, str]:
    """The same files as they were committed. A half-finished edit on disk never gets into the pin."""
    out = {}
    for name in _git(repo, "ls-tree", "-r", "--name-only", commit, "--", package).splitlines():
        inside = Path(name).parts[1:]
        if _counts(inside):
            body = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{name}"], capture_output=True, check=True).stdout
            out["/".join(inside)] = hashlib.sha256(body).hexdigest()
    return out


def make_pin(commit: str = "HEAD", finished: bool = False) -> dict:
    return {"p18_commit": _git(P18_REPO, "rev-parse", "--short=7", commit), "p18_finished": finished, "files": committed_hashes(commit),
            "needs": {name: _git(PROJECTS_DIR / name, "rev-parse", "--short=7", "HEAD") for name in NEEDED_REPOS}}


def read_pin(path: Path = PIN_FILE) -> dict:
    return json.loads(path.read_text())


def pin_name(pin: dict) -> str:
    """The short name stored in every results row."""
    files = hashlib.sha256(json.dumps(pin["files"], sort_keys=True).encode()).hexdigest()[:8]
    return f"{pin['p18_commit']}-{files}"


def differences(pin: dict, now: dict[str, str]) -> list[str]:
    old = pin["files"]
    return ([f"changed {f}" for f in sorted(old.keys() & now.keys()) if old[f] != now[f]]
            + [f"new {f}" for f in sorted(now.keys() - old.keys())] + [f"gone {f}" for f in sorted(old.keys() - now.keys())])


# [S7] P18 may be edited while this runs. So what gets imported is a copy of the pinned commit, not the folder next door.
def use_pinned(pin: dict) -> Path:
    """Puts P18 as it was committed first on the import path. Its own folder is only read, through git."""
    if PACKAGE in sys.modules and "p18_at_" not in str(sys.modules[PACKAGE].__file__):
        raise NotNow("P18 was imported from its own folder before the pinned copy was in place")
    home = DATA_DIR / f"p18_at_{pin['p18_commit']}"
    if not (home / PACKAGE).is_dir():
        home.mkdir(parents=True, exist_ok=True)
        body = subprocess.run(["git", "-C", str(P18_REPO), "archive", pin["p18_commit"], PACKAGE], capture_output=True, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(body)) as tar:
            tar.extractall(home, filter="data")
        if not (home / "data").exists():
            (home / "data").symlink_to((PROJECT_DIR / "data").resolve())     # P18 looks for its models beside its package
    same_version(pin, source_hashes(home))
    if str(home) not in sys.path:
        sys.path.insert(0, str(home))
    return home


def _package_changed(repo: Path, old: str, package: str) -> str:
    """What changed inside the one folder that gets imported. A commit to the rest of the repo doesn't count."""
    diff = subprocess.run(["git", "-C", str(repo), "diff", "--quiet", old, "HEAD", "--", package], capture_output=True, text=True)
    if diff.returncode > 1:
        raise RuntimeError(f"{repo.name}: git can't compare {old} with HEAD: {diff.stderr.strip()}")
    unsaved = _git(repo, "--no-optional-locks", "status", "--porcelain", "--", package)
    return " and ".join(["committed changes"] * diff.returncode + ["uncommitted changes"] * bool(unsaved))


def moved_repos(pin: dict, projects: Path = PROJECTS_DIR, packages: dict[str, str] = NEEDED_REPOS) -> list[str]:
    """Earlier builds whose imported package is no longer the pinned one."""
    found = {name: _package_changed(projects / name, old, packages[name]) for name, old in pin["needs"].items()}
    return [f"{name} since {pin['needs'][name]}: {what} in {packages[name]}" for name, what in found.items() if what]


def window_owner(window: Path = WINDOW_DIR) -> str | None:
    """Who holds the shared timing window, or None."""
    if not window.is_dir():
        return None
    owner = window / "owner.txt"
    lines = owner.read_text().splitlines() if owner.exists() else []
    return next((line.split(":", 1)[1].strip() for line in lines if line.startswith("worker:")), "someone")


# [S7] Three questions before the first ring: is P18 finished, is it the pinned version, is the machine free?
def may_call(pin: dict, now: dict[str, str], owner: str | None) -> None:
    """Raises NotNow with the reason. Spoken calls only. Typed calls need just the pin."""
    if not pin["p18_finished"]:
        raise NotNow("P18 is not finished, so no spoken call is placed. The orchestrator sets that flag.")
    same_version(pin, now)
    free_machine(owner)


def free_machine(owner: str | None) -> None:
    """Typed calls and the judge also stay out of other people's timing windows."""
    if owner and not owner.endswith(ME):
        raise NotNow(f"{owner} holds the timing window. Nothing was started.")


def same_version(pin: dict, now: dict[str, str]) -> None:
    if changed := differences(pin, now):
        raise NotNow("P18 is not the pinned version: " + ", ".join(changed[:8]) + (" ..." if len(changed) > 8 else ""))
