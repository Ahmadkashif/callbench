"""The demo: break the agent, and see whether the gate notices.

What it is: ten typed test calls to P18 as it is and ten to a broken one, both
live, the gate between them, two recordings, and the scorecard of the 100
saved spoken calls.
Why it exists in a voice agent: a gate is only worth something if someone has
seen it say no.
The judge doesn't run here. Its answers to these very words were saved before.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from p19_evals import OUTPUT_DIR, gate, judge, labels, scenarios, scorecard, target
from p19_evals.after_test import stricter

JUDGE_MINUTES = 0.0
PHONE_RATE_HZ = 8_000


def _typed(pin: str, break_name: str) -> list[dict]:
    from p19_evals import textmode
    calls = [s for s in scenarios.load("test") if s.id in scenarios.SMOKE]
    rows = textmode.run(calls, pin, break_name)
    scored, left = judge.score_rows(rows, "qwen3-4b", 1, JUDGE_MINUTES, cached_only=True)
    if left:
        print(f"  {left} answers of the judge are not saved on this machine, so courtesy and account knowledge stay out. Run `judge` first.")
        return rows
    return scored


def _why(rows: list[dict], verdict) -> None:
    """The line that did it, for the first call the gate names."""
    for row in rows:
        bad = [v for v in row.get("verdicts", {}).values() if v["pass"] is False]
        if bad:
            print(f'  for example {row["call"]}: "{bad[0]["quote"]}"\n  the judge: {bad[0]["reason"]}')
            return
    failed = next((r for r in rows if r["mistakes"] and any(r["scenario"] in line for line in verdict.broke)), None)
    if failed:
        print(f"  for example {failed['call']}: {'; '.join(failed['mistakes'])}")


# [S14] Same calls, same gate, one thing broken.
def check(pin: str, break_name: str) -> int:
    print(f"\n1. Ten typed test calls to P18 as it is, and ten again. P18 {pin}")
    base = _typed(pin, "")
    known = gate.read_known()
    print(gate.show(gate.compare(base, _typed(pin, ""), known=known)))
    print(f"\n2. The same ten calls to an agent broken on purpose: {break_name}")
    broken = _typed(pin, break_name)
    verdict = gate.compare(base, broken, known=known)
    print(gate.show(verdict))
    _why(broken, verdict)
    if unsure := stricter([r for r in broken if "verdicts" in r]):
        print(f"  in {len(unsure)} more calls the judge contradicted itself. That counts as no score, and the gate doesn't stop on it")
    return verdict.code


def play(path: Path, start_s: float, seconds: float) -> None:
    """A piece of a recording. The caller is on the left, the agent on the right."""
    if not path.exists():
        print(f"  {path.name} is not on this machine. Recordings are never committed")
    elif not shutil.which("aplay"):
        print(f"  no aplay here. The recording is {path.name}")
    else:
        import soundfile
        sound, rate = soundfile.read(path, start=int(start_s * PHONE_RATE_HZ), frames=int(seconds * PHONE_RATE_HZ), dtype="int16")
        subprocess.run(["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-c", "2", "-r", str(rate), "-"], input=sound.tobytes(), check=False)


def _saved(name: str) -> list[dict]:
    path = OUTPUT_DIR / name
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def longest_wait(rows: list[dict]) -> tuple[dict, dict] | None:
    """(call, line): the longest silence a caller sat through."""
    waits = [(line["wait_ms"], i, line) for i, r in enumerate(rows) for line in r["lines"] if line.get("wait_ms")]
    if not waits:
        return None
    _, i, line = max(waits, key=lambda w: w[:2])
    return rows[i], line


def run(args) -> int:
    from p19_evals.runner import SOUND_DIR
    pin = target.read_pin()
    target.free_machine(target.window_owner())
    target.use_pinned(pin)
    code = check(target.pin_name(pin), args.broken)
    rows = _saved(args.rows)
    if args.sound and (found := longest_wait(rows)):
        row, line = found
        print(f"\n3. The longest silence in the saved calls: {row['call']}, {line['wait_ms'] / 1000:.1f} s before \"{line['text'][:60]}...\"")
        play(SOUND_DIR / args.rows.split("_judged")[0].removesuffix(".jsonl") / f"{row['call']}.wav", max(0.0, line["at"] - line["wait_ms"] / 1000 - 3), args.seconds)
    if rows:
        print(f"\n4. The scorecard of the saved spoken calls ({args.rows}). Read from disk, not made now.")
        print(scorecard.show(rows, agreement_known=labels.read("owner") is not None))
    else:
        print(f"\n4. {args.rows} is not there yet, so there is no scorecard to show.")
    print(f"\nThe gate's answer to the broken agent: {'it said no' if code else 'it let it through'}.")
    return 0
