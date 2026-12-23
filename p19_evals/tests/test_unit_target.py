"""When a call may be placed, and where files may be written."""
import subprocess
import sys

import pytest

from p19_evals import DATA_DIR, PROJECT_DIR, guard, target

PIN = {"p18_commit": "abc1234", "p18_finished": True, "files": {"a.py": "1", "b.py": "2"}, "needs": {}}


def test_unfinished_means_no_call():
    with pytest.raises(target.NotNow, match="not finished"):
        target.may_call(PIN | {"p18_finished": False}, PIN["files"], None)


def test_a_changed_file_means_no_call():
    with pytest.raises(target.NotNow, match="changed b.py, new c.py, gone a.py"):
        target.may_call(PIN, {"b.py": "3", "c.py": "4"}, None)


def test_somebody_elses_window_means_no_call():
    with pytest.raises(target.NotNow, match="worker-3"):
        target.may_call(PIN, PIN["files"], "voice-stack-worker-3")
    target.may_call(PIN, PIN["files"], None)
    target.may_call(PIN, PIN["files"], "voice-stack-worker-1")


def test_the_window_is_read_from_the_lock(tmp_path):
    assert target.window_owner(tmp_path / "none") is None
    (tmp_path / "owner.txt").write_text("worker: voice-stack-worker-4\nproject: P18\n")
    assert target.window_owner(tmp_path) == "voice-stack-worker-4"


def test_the_saved_pin_is_the_finished_p18():
    pin = target.read_pin()
    assert pin["p18_commit"] == "5fea6b7" and pin["p18_finished"] is True


def test_writes_stay_in_this_project(tmp_path):
    assert guard.allowed(PROJECT_DIR / "p19_evals" / "outputs" / "x.txt") and guard.allowed(DATA_DIR / "calls" / "x.wav") and guard.allowed(tmp_path / "x")
    assert not guard.allowed(PROJECT_DIR / "data" / "other" / "x") and not guard.allowed(PROJECT_DIR.parent / "p18-warmpass" / "x")
    assert not guard.allowed(PROJECT_DIR / ".." / "x")


def test_the_guard_stops_real_code_in_its_own_process(tmp_path):
    code = ("import os, sqlite3\nfrom p19_evals import guard, PROJECT_DIR\nguard.install()\nout = PROJECT_DIR.parent / 'p19_guard_test_should_not_exist'\n"
            "tries = [lambda: open(out, 'w'), lambda: out.mkdir(), lambda: sqlite3.connect(out), lambda: os.rename(PROJECT_DIR / 'vl', out)]\n"
            "for t in tries:\n    try: t(); print('wrote')\n    except guard.WrongFolder: print('stopped')\n"
            f"open({str(tmp_path / 'ok')!r}, 'w').close(); open(PROJECT_DIR / 'vl').close(); print('fine')")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=PROJECT_DIR)
    assert out.stdout.split() == ["stopped"] * 4 + ["fine"], out.stderr
