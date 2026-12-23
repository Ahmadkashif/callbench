# Callbench

Automated test calls scored on the same five criteria answering-service judges use.

P19 of a 20-build voice AI portfolio: **Eval Harness + Cascade vs S2S**. Written with Claude Code; `CLAUDE.md` holds the rules the agent follows.

**Customer:** Answering services competing for ATSI awards and certifications.

**The problem, in their words** (paraphrased from research notes): "Judges place test calls for months to rank us; we have no harness of our own."

**Status:** Not started.

## Run it

From this folder, once it is built:

```
./vl -m p19_evals demo
./vl -m pytest p19_evals -q
```

`./vl` runs the shared environment of the study-track workspace on 8 of the 16 cores at low priority. Outside that workspace, use any Python 3.12 environment with numpy, scipy, torch (CPU) and the packages in `requirements-extra.txt`.

## Read more

- `docs/BRIEF.md`: the customer brief: what changes, the demo, the number, what not to claim.
- `docs/SPEC.md`: the full project spec from the roadmap.
- Deck: `../../study-track/tours/p19.html`
- `CLAUDE.md`: the rules the building agent follows.

## Licence

Code and docs: MIT (see `LICENSE`). Third-party data and anything derived from it keep their own licences, listed in `NOTICE.md`.

## Contributing

Commits and pull requests follow `~/Desktop/code/GITHUB-WORKFLOW.md`. Read it before any git or GitHub command.
