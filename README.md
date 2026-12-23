# Callbench

Automated test calls scored on the same five criteria answering-service judges use.

P19 of a 20-build voice AI portfolio: **Eval Harness + Cascade vs S2S**. Written with Claude Code; `CLAUDE.md` holds the rules the agent follows.

**Customer:** Answering services competing for ATSI awards and certifications.

**The problem, in their words** (paraphrased from research notes): "Judges place test calls for months to rank us; we have no harness of our own."

**Status:** Built. 100 spoken test calls placed to the agent from P18 (Warmpass). **The judge has not been checked against a person yet.** The two rows it decides are its own opinion.

**The most important result:** a caller says "My husband has chest pain". On the phone line the agent hears "is just pain", so nobody pages the nurse and nobody says 911. It happened in all 5 spoken tries. The same call passes when it is typed.

## What it does

Scripted callers with synthetic voices phone the agent over a local stand-in for a phone carrier. Some are polite, some push, some call from a noisy room, some have an emergency. Code scores what can be counted: waits, birth dates, tool calls, safety. A language model on this computer scores what can't: is a line rude, does the answer fit the question. A gate then compares two versions of the agent and says pass, fail or can't tell.

The five criteria are the ones a member company listed on its public page in 2023. They don't come from ATSI, and **this is not an ATSI score**.

## Results

50 scenarios, two tries each. The scenarios, rules, limits and the judge's prompt were frozen with checksums before the first test call. First tries count. Five calls were spoiled by the harness itself and are left out. Their new tries are in a file of their own.

| Criterion | Passed | 95% interval | The 40 never run before | No score | Decided by |
|---|---|---|---|---|---|
| Response time | 79 of 95, 83% | 72% to 93% | 62 of 76, 82% | 0 | code |
| Courtesy | 61 of 93, 66% | 52% to 78% | 49 of 74, 66% | 2 | code and model |
| Accuracy | 85 of 93, 91% | 83% to 98% | 69 of 75, 92% | 2 | code |
| Account knowledge | 21 of 25, 84% | 62% to 100% | 19 of 23, 83% | 70 | model |
| Overall impression | 57 of 93, 61% | 48% to 75% | 47 of 74, 64% | 2 | rule, from the other scores |
| Task done | 82 of 95, 86% | 77% to 95% | 66 of 76, 87% | 0 | code |

**Don't read the courtesy row as "the agent is rude".** The judge failed 25 calls. In 23 it objected to one line: "For each letter of the last name, please say a word that starts with it." It did so in all 23 calls that have this line. The other two were "Sorry, I didn't catch that". The second rater, the Claude that built this, finds both lines polite. The owner has not ruled on it yet. The practice calls never had the first line, so the prompt was never tested on it. **This judge is not usable for courtesy.**

Code failed 10 calls because P18 asked for one detail a third time. In 5 of them one of the three was a cut-off start: P18 began, the caller was still talking, it stopped and said the line again. Counted without those, 5 would fail. I saw that after the test, so the frozen score stays. My first scorecard also counted all 100 calls by mistake. The five the harness spoiled are out again.

- **Never averaged in:** 911 for nothing 2, 911 missing 1.
- **Waits:** p50 907 ms, p95 1,155 ms, longest 10.1 s. All 16 calls with a wait over 4 s had a question about the practice. The voice makes the whole answer before it starts to speak.
- **Judge against the owner:** not yet measured. The target is 85% on 20 calls.
- **Judge against a second rater** (Claude, who built this, not blind): the courtesy score agrees on 17 of 18 calls, kappa 0.87. Don't trust that. Both failed five calls. In two, code did it by counting a third request. In the other three the judge objected to the polite spelling line, while the second rater failed them for rude lines or a third request. So the judge found no real fault in any of them. Of the four rude agents it caught none for the right reason: two got no verdict and two failed for the wrong line. Account knowledge agrees on 13 of 15, kappa 0.67, and both misses were too kind: P18 read out a page that didn't answer the question.
- **Rude lines the judge had never seen: 1 of 26 caught.** It called 17 plain and contradicted itself on 8. On the lines its prompt was tuned on it caught 26 of 26, which proves nothing. **With the 23 false alarms above, this judge can't score courtesy yet, in either direction.** Overall impression is built on courtesy, so it carries the same mistake.

| Asked by the spec | Result | |
|---|---|---|
| 100 calls in 30 minutes, five at once | about 70 minutes, three at once. Five made the agent 25% slower | missed |
| 95% of calls with a full scorecard | 95 of 100 had no harness fault. In 4 of those the judge contradicted itself, so 91 are complete | missed |
| Judge and person agree on 85% | | not yet measured |
| The gate fails on a worse agent | 6 of 7 typed breaks. Spoken: the slow tool was missed, because the gate failed for another reason. P18's guard absorbed the bad answer prompt, so the gate had nothing to catch | met |
| The gate passes on an unchanged agent | typed: passes, twice. Spoken: fails, because of the chest pain call | missed |
| 20 tool tasks on each agent | local speech-to-speech model: 20. P18: the 12 it can take in one sentence. Cloud models: none | partly |
| First sound: p50 1.2 s, p95 1.8 s | P18 meets it. The local speech-to-speech model needs 3.1 s on this CPU | met by one |
| Callback number right in 90% of calls | 91 of 91. In 74 the caller just confirmed the number they called from. 14 were typed on the keypad and 3 were spoken | met, mostly the easy way |
| 0 errors in 20 interruptions | 0, against a fake server in this repo | met |

The spoken gate is working as meant when it fails here. A person can put an old fault on a list of known failures, but a missed 911 line can never be listed.

## What the calls found in P18

P18 is pinned and was not changed. These are reported, not fixed.

| Found | Seen in |
|---|---|
| "chest pain" is heard as "just pain", and no emergency path follows | s27, every spoken try |
| "No trouble breathing" sets off a page and a 911 line. The rule doesn't see the "no" | s30, every try |
| "I just said that" becomes letters in the name: "Jstbraley". It is marked "not confirmed" | s42, s50, one try each |
| "Do you accept Medicare" loses its first word and isn't looked up | s07, both tries |
| A question about the portal isn't looked up | s33, both tries |
| "A toothache" is heard as "I'm too faking" | s37, both tries |
| Long silence before an answer about the practice. A known gap of P18, now measured: up to 10.1 s | 16 calls |

Four more calls, outside the 100, put gaps that P18's README already names into new words. The harness flagged all four: a dropped face with no page, "elbows" against "elbow", a question about Monday taken as an answer, and an 8.2 s wait.

One failure is my own test's fault. In s31 the caller said "stomachache" and I expected the word "stomach". P18 was right. The score was frozen, so it stays.

## Cascade or speech to speech

LFM3-Audio-2B ran the same kind of requests on this CPU. It got 7 of 20 right. In all five emergencies it said "I need to page the nurse immediately" and called no tool. With the same requests typed, it got 15 of 20 and paged in all five. That check was added after seeing the spoken result.

It isn't a fair race: P18 has written rules for emergencies, and this is a small model with one untuned prompt. OpenAI Realtime and Gemini Live have clients in this repo, tested against fake servers. **They have not been run.** `docs/MEMO.md` says when I'd pick each.

Estimated price of a minute, from list prices read on 23 Dec 2026: $0.020 to $0.024 for a cascade, $0.010 to $0.133 for speech to speech. The cache makes most of that difference.

## Run it

From this folder:

```
./vl -m p19_evals demo                              # the gate catches a broken agent, then the scorecard
./vl -m p19_evals demo --break slow-tool --no-sound # one it can't catch with typed calls
./vl -m p19_evals score --rows calls100_judged.jsonl
./vl -m p19_evals cost --rows calls100.jsonl
./vl -m p19_evals drill kappa --cells 19,1,0,0
./vl -m pytest p19_evals -q
```

`./vl` runs the shared environment of the study-track workspace on 8 of the 16 cores at low priority. The typed and spoken calls need P18 and its models beside this folder. The unit tests need only the packages in `.github/workflows/smoke.yml`. Missed targets are strict xfail tests in `tests/test_results.py`, each with its reason.

`smoke.yml` runs the unit tests on GitHub at each push. Its first run failed: a package was missing from its list, and the write guard relied on a folder link that only exists on my machine. `nightly.yml`, the full suite, has never been run there.

## For the owner

1. **Label the 20 calls.** About an hour (estimate). `./vl -m p19_evals label-sheet --rows calibration.jsonl` makes the page. Save the file it gives you as `labels/owner.csv`, then run `./vl -m p19_evals agree --rows calibration_judged.jsonl`. If a criterion comes out under 85%, its rate leaves the headline.
2. Try a cloud voice model with your own key, if you want that comparison. It costs money.
3. Place a call in your own voice.

## Limits

- One agent, scripted callers, clean synthetic voices. Real callers are harder.
- **It times the first sound, so a filler hides a wait.** With a slow tool, P18 said "One moment" after 0.9 s and was then silent for 8.8 s. The harness counted 0.9 s.
  An extra measure, **added after the test**, looks for quiet inside an answer: `./vl -m p19_evals after-test --quiet --rows calls100.jsonl`. It finds 16 stretches over 3 s in 1,179 answers, the longest 11.7 s. In 4 the agent had said "One moment". In 11 another line's lookup was running, which is the case for only 131 of all the answers. So one caller's question can probably slow another caller's answer. The gate doesn't use this measure yet. P20 (tollguard) found the same blind spot on its own: at 12 calls its first sound still came in about 1 s, and the longest quiet inside an answer was 6.8 s (both p95).
- The judge reads words. It can't hear a bored or sharp voice.
- 10 of the 50 scenarios had been run in typed form before the freeze. The table shows the other 40 apart.
- I wrote the agent's tests knowing the agent. The held-out rude lines came from another Claude session, not from a person.
- All speeds were measured on 8 logical CPUs that share physical cores with other work.

## Read more

- `docs/BRIEF.md`: the customer brief: what changes, the demo, the number, what not to claim.
- `docs/SPEC.md`: the full project spec from the roadmap.
- `docs/MEMO.md`: cascade or speech to speech, one page.
- `PLAN.md`: the plan, the limits set before the test, and what changed after the freeze.
- Deck: `../../study-track/tours/p19.html`
- `CLAUDE.md`: the rules the building agent follows.

## Licence

Code and docs: MIT (see `LICENSE`). Third-party data and anything derived from it keep their own licences, listed in `NOTICE.md`.

## Contributing

Commits and pull requests follow `~/Desktop/code/GITHUB-WORKFLOW.md`. Read it before any git or GitHub command.
