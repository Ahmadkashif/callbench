"""Command line for Callbench. Every knob is a flag.

    ./vl -m p19_evals pin [--check]      which P18 is under test, and what differs on disk
    ./vl -m p19_evals scenarios          the test calls, counted and hashed
    ./vl -m p19_evals text --suite smoke [--break rude-lines] [--save name.jsonl] [--show s06]
    ./vl -m p19_evals calls --suite dev --at-once 3 --save dev.jsonl
    ./vl -m p19_evals judge --rows a.jsonl [--save b.jsonl]
    ./vl -m p19_evals score --rows b.jsonl
    ./vl -m p19_evals label-sheet --rows calibration.jsonl
    ./vl -m p19_evals agree --rater owner --rows b.jsonl
    ./vl -m p19_evals gate --base a.jsonl --new b.jsonl
    ./vl -m p19_evals drill kappa|clamp|gate
"""
from __future__ import annotations

import argparse
import json

from p19_evals import CRITERIA, OUTPUT_DIR, breaks, guard, metrics


def _pin(args) -> int:
    from p19_evals import target
    if args.write:
        guard.safe(target.PIN_FILE).write_text(json.dumps(target.make_pin(args.commit, args.finished), indent=1) + "\n")
    pin = target.read_pin()
    changed = target.differences(pin, target.source_hashes())
    moved = target.moved_repos(pin)
    print(f"P18 pinned at {target.pin_name(pin)}, {len(pin['files'])} files. Finished: {'yes' if pin['p18_finished'] else 'no'}")
    print("on disk: " + (", ".join(changed) or "the same"))
    print("earlier builds: " + (", ".join(moved) or "what gets imported is the same as at the pinned commits"))
    return int(args.check and bool(changed or moved))


def _scenarios(args) -> int:
    from collections import Counter

    from p19_evals import scenarios
    for split in scenarios.SPLITS:
        calls = scenarios.load(split)
        kinds = ", ".join(f"{n} {k}" for k, n in Counter(s.kind for s in calls).items())
        print(f"{split:<13}{len(calls):>3} calls  {scenarios.frozen_print(split)}  {kinds}. With a question about the practice: {sum(bool(s.topic) for s in calls)}")
    return 0


def suite(name: str, only: str = "") -> list:
    from p19_evals import scenarios
    calls = scenarios.load("test" if name in ("smoke", "full") else name)
    wanted = set(only.split(",")) if only else set(scenarios.SMOKE) if name == "smoke" else {s.id for s in calls}
    return [s for s in calls if s.id in wanted]


def _print_row(row: dict, show: bool) -> None:
    why = [f"asks again: {k} ({v})" for k, v in row["asked_again"].items()] if row["expected_end"] != "emergency" else []
    why += row["mistakes"] + [name for name, failed in row["safety"].items() if failed] + ([row["error"]] if row["error"] else [])
    why += [f"asked for {d} too often" for d in metrics.asked_too_often(row["lines"])]
    print(f"{row['call']:<7}{row['kind']:<12}{'done' if row['task_done'] else 'NOT DONE':<10}{row['end']:<11}{'; '.join(why)}")
    if show:
        print("\n".join(f"    {line['who'].upper():<7}{line['text']}" for line in row["lines"]))


def _text(args) -> int:
    from p19_evals import target, textmode
    target.free_machine(target.window_owner())
    pin = target.read_pin()
    target.use_pinned(pin)
    rows = textmode.run(suite(args.suite, args.only), target.pin_name(pin), args.broken, args.repeat)
    shown = set(args.show.split(","))
    for row in rows:
        _print_row(row, row["scenario"] in shown or args.show == "all")
    print(f"typed calls: {sum(r['task_done'] for r in rows)} of {len(rows)} done. P18 {target.pin_name(pin)}{', broken: ' + args.broken if args.broken else ''}")
    if args.save:
        (OUTPUT_DIR / args.save).write_text("".join(json.dumps(r) + "\n" for r in rows))
    return 0


def _calls(args) -> int:
    import resource

    from p19_evals import runner, scenarios, target
    target.may_call(target.read_pin(), target.source_hashes(), target.window_owner())
    pin = target.read_pin()
    target.use_pinned(pin)
    calls = suite(args.suite, args.only)
    if args.prepare:
        print(f"{runner.prepare(calls)} clips ready, all synthetic voices")
        return 0
    faults = scenarios.calibration_breaks() if args.suite == "calibration" else {}
    jobs = [(s, n, faults.get(s.id, args.broken)) for n in range(1, args.repeat + 1) for s in calls]
    people = scenarios.load("test" if args.suite in ("smoke", "full") else args.suite)
    rows, left = runner.run(jobs, people, target.pin_name(pin), args.save, args.at_once, args.threads, args.minutes, lambda row: _print_row(row, args.show))
    print(f"spoken calls: {sum(r['task_done'] for r in rows)} of {len(rows)} done, {left} calls left. {args.at_once} at once, {args.threads} threads each. "
          f"Peak memory {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.2f} GB")
    if not left:
        (OUTPUT_DIR / args.save).write_text("".join(json.dumps(r) + "\n" for r in rows))
    return 0


def _rows(names: str) -> list[dict]:
    return [json.loads(line) for name in names.split(",") for line in (OUTPUT_DIR / name).read_text().splitlines()]


def _agree(args) -> int:
    from p19_evals import LABEL_DIR, labels
    rows = _rows(args.rows)
    from p19_evals.sheet import label_name
    name = label_name if len({label_name(r) for r in rows}) == len(rows) else lambda r: r["call"]
    verdicts = {(name(r), c): r["scores"].get(c) for r in rows for c in r["scores"]}
    print(labels.table(args.rater, verdicts, {name(r) for r in rows if r["break"]}, LABEL_DIR / args.folder))
    return 0


def _score(args) -> int:
    from p19_evals import labels, scorecard
    print(scorecard.show(_rows(args.rows), agreement_known=labels.read("owner") is not None))
    return 0


def _after_test(args) -> int:
    from p19_evals import after_test
    if args.quiet:
        from p19_evals import quiet
        from p19_evals.runner import SOUND_DIR
        print(quiet.report(_rows(args.rows), SOUND_DIR / args.rows.split("_judged")[0].removesuffix(".jsonl"), args.over))
        return 0
    print(after_test.report(_rows(args.rows)))
    return 0


def _demo(args) -> int:
    from p19_evals import demo
    return demo.run(args)


def _s2s(args) -> int:
    from p19_evals import target
    pin = target.read_pin()
    target.use_pinned(pin)
    from p19_evals.s2s import bench, talks, tasks
    if args.arm == "p18":
        target.free_machine(target.window_owner())
        rows = bench.cascade_rows()
        for r in rows:
            print(f"{r['task']} {'right' if r['right'] else 'WRONG':<6}heard \"{r['heard']}\"" + (f"   <- {r['wrong']}" if r["wrong"] else ""))
        print(f"P18's ears and rules: {sum(r['right'] for r in rows)} of {len(rows)}. Booking and transfer are left out: P18 does them after its questions")
    elif args.step == "typed":
        rows = bench.run_typed(args.threads)
        for r in rows:
            print(f"{r['task']} {'right' if r['right'] else 'WRONG':<6}{', '.join(t['name'] for t in r['called']) or 'no tool'}" + (f"   <- {r['wrong']}" if r["wrong"] else "") + f'  "{r["text"][:110]}"')
        print(f"the same requests typed, first answer only: {sum(r['right'] for r in rows)} of {len(rows)}. Added after seeing the spoken result")
    else:
        which = args.only.split(",") if args.only else {"probe": bench.PROBE_TASKS, "tasks": [t.id for t in tasks.TASKS], "talks": [t.id for t in talks.TALKS]}[args.step]
        rows = bench.load(args.save)

        def keep(row: dict) -> None:
            print(bench.line(row), flush=True)
            if args.save:
                bench.save(bench.load(args.save) + [row], args.save)
        rows, facts, left = bench.run(which, args.threads, keep, args.minutes, rows)
        print(bench.summary(rows, facts) + (f"\n{left} left: run it again" if left else ""))
        return 0
    if args.save:
        bench.save(rows, args.save)
    return 0


def _sheet(args) -> int:
    from p19_evals import runner, sheet
    print(f"open this page in a browser: {sheet.write(_rows(args.rows), runner.SOUND_DIR / args.rows.removesuffix('.jsonl'))}")
    return 0


def _judge(args) -> int:
    from p19_evals import judge
    rows = _rows(args.rows)
    done, left = judge.score_rows(rows, args.judge_model, args.judge_threads, args.minutes, args.cached_only)
    judge.print_verdicts(done, args.show)
    print(f"{len(done)} of {len(rows)} calls judged" + (f", {left} questions left: run it again" if left else "") + f". Rubric {judge.rubric.frozen_print()}")
    if args.save:
        (OUTPUT_DIR / args.save).write_text("".join(json.dumps(r) + "\n" for r in done))
    return 0


def _gate(args) -> int:
    from p19_evals import gate
    base, new = _rows(args.base), _rows(args.new)
    verdict = gate.compare(base, new, gate.Limits(p95_worse=args.limit_p95, success_drop=args.limit_success, wer_rise=args.limit_wer), gate.read_known())
    print(gate.show(verdict))
    return verdict.code


def _endpoint(args) -> int:
    from p19_evals import endpoint
    endpoint.run(args)
    return 0


def _cost(args) -> int:
    from p19_evals import cost
    cost.run(args)
    return 0


def _sanity(args) -> int:
    from p19_evals import sanity
    sanity.run(args)
    return 0


def _report(args) -> int:
    from p19_evals import report
    report.run(args)
    return 0


def _drill(args) -> int:
    from p19_evals import drills
    {"kappa": drills.run_kappa, "clamp": drills.run_clamp, "gate": drills.run_gate}[args.name](args)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="p19_evals", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = parser.add_subparsers(dest="what", required=True)
    pin = what.add_parser("pin")
    pin.add_argument("--check", action="store_true", help="exit 1 when anything differs from the pin")
    pin.add_argument("--write", action="store_true", help="make a new pin from a commit. The finished flag goes back to no")
    pin.add_argument("--commit", default="HEAD")
    pin.add_argument("--finished", action="store_true", help="with --write: P18 is done, so spoken calls are allowed")
    what.add_parser("scenarios")
    text = what.add_parser("text", help="typed calls: no sound, no model")
    text.add_argument("--suite", default="smoke", choices=("smoke", "full", "dev", "calibration", "gaps"))
    text.add_argument("--only", default="", help="scenario ids, joined by commas")
    text.add_argument("--break", dest="broken", default="", choices=("", *breaks.NAMES))
    text.add_argument("--repeat", type=int, default=1)
    text.add_argument("--show", default="", help="print the transcript of these ids, or all")
    text.add_argument("--save", default="", help="file name in outputs/")
    calls = what.add_parser("calls", help="spoken calls to P18 on this machine. Resumes")
    calls.add_argument("--suite", default="smoke", choices=("smoke", "full", "dev", "calibration", "gaps"))
    calls.add_argument("--only", default="", help="scenario ids, joined by commas")
    calls.add_argument("--break", dest="broken", default="", choices=("", *breaks.NAMES))
    calls.add_argument("--repeat", type=int, default=1, help="tries of each scenario")
    calls.add_argument("--at-once", type=int, default=1, help="phone lines")
    calls.add_argument("--threads", type=int, default=4, help="for each line's ears, and for the shared voice")
    calls.add_argument("--minutes", type=float, default=20.0, help="no call starts that could end after this")
    calls.add_argument("--save", default="calls.jsonl", help="file name. A second run with this name goes on where it stopped")
    calls.add_argument("--prepare", action="store_true", help="only make the callers' voices")
    calls.add_argument("--show", action="store_true", help="print the transcripts")
    judge = what.add_parser("judge", help="score saved calls with the local model. Resumes")
    judge.add_argument("--rows", required=True, help="saved calls in outputs/, files joined by commas")
    judge.add_argument("--save", default="", help="file name in outputs/ for the rows with verdicts")
    judge.add_argument("--judge-model", default="qwen3-4b", choices=("qwen3-4b",))
    judge.add_argument("--judge-threads", type=int, default=4)
    judge.add_argument("--minutes", type=float, default=2.5, help="stop after this long. What is done stays done")
    judge.add_argument("--cached-only", action="store_true", help="load no model: use only answers it gave before to the same words")
    judge.add_argument("--show", default="fail", choices=("fail", "all", "none"))
    demo = what.add_parser("demo", help="break the agent, watch the gate, hear a call, read the scorecard")
    demo.add_argument("--break", dest="broken", default="rude-lines", choices=breaks.NAMES)
    demo.add_argument("--rows", default="calls100_judged.jsonl", help="saved spoken calls in outputs/")
    demo.add_argument("--seconds", type=float, default=20.0, help="how much of the recording to play")
    demo.add_argument("--no-sound", dest="sound", action="store_false")
    s2s = what.add_parser("s2s", help="the local audio model: a probe, the 20 spoken tool tasks, or 10 short conversations")
    s2s.add_argument("step", choices=("probe", "tasks", "talks", "typed"))
    s2s.add_argument("--arm", default="lfm3", choices=("lfm3", "p18"))
    s2s.add_argument("--only", default="", help="task ids, joined by commas")
    s2s.add_argument("--threads", type=int, default=4, help="for the audio model, at most 4")
    s2s.add_argument("--minutes", type=float, default=60.0, help="nothing starts that could end after this")
    s2s.add_argument("--save", default="", help="file name in outputs/. A second run with this name goes on where it stopped")
    extra = what.add_parser("after-test", help="rude lines counted one by one, and one stricter rule thought of after seeing the test")
    extra.add_argument("--rows", required=True, help="judged calls in outputs/, files joined by commas")
    extra.add_argument("--quiet", action="store_true", help="instead: the longest quiet inside an answer, from the recordings of one saved run")
    extra.add_argument("--over", type=float, default=3.0, help="seconds")
    score = what.add_parser("score", help="the scorecard, from saved and judged calls")
    score.add_argument("--rows", required=True, help="in outputs/")
    page = what.add_parser("label-sheet", help="make the owner's page from the calibration calls")
    page.add_argument("--rows", required=True, help="spoken calls, in outputs/")
    agree = what.add_parser("agree", help="the judge against a person's labels")
    agree.add_argument("--rater", default="owner", choices=("owner", "claude-second-rater"))
    agree.add_argument("--rows", required=True, help="judged calls, in outputs/")
    agree.add_argument("--folder", default="", help="folder inside labels/, such as dev")
    gate = what.add_parser("gate", help="exit 0 pass, 1 fail, 2 can't tell")
    gate.add_argument("--base", required=True)
    gate.add_argument("--new", required=True)
    gate.add_argument("--limit-p95", type=float, default=0.10, help="share")
    gate.add_argument("--limit-success", type=float, default=3.0, help="points")
    gate.add_argument("--limit-wer", type=float, default=2.0, help="points")
    end = what.add_parser("endpoint", help="30 conversations with planted pauses, four ways to end a turn")
    end.add_argument("--arm", nargs="+", choices=("vad800", "vad300", "smartturn", "ours"), default=["vad800", "vad300", "smartturn", "ours"])
    end.add_argument("--fallback-ms", type=int, default=3_000, help="silence after which a model that says no answers anyway")
    end.add_argument("--conversations", type=int, default=30)
    price = what.add_parser("cost", help="what the same calls would cost on cloud services. Estimates")
    price.add_argument("--rows", default="spoken_full.jsonl", help="spoken calls, in outputs/")
    price.add_argument("--prompt-tokens", type=int, default=1_500, help="instructions, facts and tool descriptions, read again for every answer")
    sane = what.add_parser("sanity", help="write down the agent's side of some recordings and compare it with its text")
    sane.add_argument("--rows", default="spoken_full.jsonl")
    sane.add_argument("--count", type=int, default=20)
    sane.add_argument("--threads", type=int, default=1)
    html = what.add_parser("report", help="one HTML page from judged calls, failures first")
    html.add_argument("--rows", default="spoken_full_judged.jsonl")
    html.add_argument("--title", default="Callbench scoring report")
    html.add_argument("--needs-a-person", nargs="*", default=[], choices=CRITERIA, help="criteria the model may not decide")
    drill = what.add_parser("drill")
    drill.add_argument("name", choices=("kappa", "clamp", "gate"))
    drill.add_argument("--cells", default="16,1,2,1", help="kappa: both pass, only the judge passes, only the person passes, both fail")
    drill.add_argument("--times", type=int, default=20, help="clamp: how many interruptions")
    drill.add_argument("--slower", type=float, default=0.15, help="gate: how much longer the new waits are, as a share")
    args = parser.parse_args()
    guard.install()
    return {"pin": _pin, "scenarios": _scenarios, "text": _text, "calls": _calls, "judge": _judge, "agree": _agree, "score": _score, "after-test": _after_test, "label-sheet": _sheet, "gate": _gate, "endpoint": _endpoint, "cost": _cost, "report": _report, "sanity": _sanity, "s2s": _s2s, "demo": _demo, "drill": _drill}[args.what](args)


if __name__ == "__main__":
    raise SystemExit(main())
