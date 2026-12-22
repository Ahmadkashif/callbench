# Callbench

Automated test calls scored on the same five criteria answering-service judges use.

P19 of the voice AI study track: **Eval Harness + Cascade vs S2S**. Private repo.

**Customer:** Answering services competing for ATSI awards and certifications.

**Their pain:** "Judges place test calls for months to rank us; we have no harness of our own."

**Status:** Not started.

## Run it

From this folder, once it is built:

```
./vl -m p19_evals demo
./vl -m pytest p19_evals -q
```

`./vl` runs the shared voicelab environment on 8 of the 16 cores at low priority.

## Read more

- `docs/BRIEF.md`: the customer brief: what changes, the demo, the number, what not to claim.
- `docs/SPEC.md`: the full project spec from the roadmap.
- Deck: `../../study-track/tours/p19.html`
- `CLAUDE.md`: the rules the building agent follows.
