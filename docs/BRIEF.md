# Customer brief: P19 Eval Harness + Cascade vs S2S (Callbench)

Written 22 Dec 2026. The customer problem was picked from a research vault of real-world problems; this brief aims the build at it.

**Scope:** Fits the spec

**Customer:** Answering services competing for ATSI awards and certifications

**The problem, as the customer would put it** (a paraphrase from research notes, not a quote from a real person): "Judges place test calls for months to rank us; we have no harness of our own."

**Evidence:** Line backed by a URL. Research vault entry `niches/answering-services/test-call-evaluators/profile.md`.

## What changes in the build

- The judge scores the five criteria the ATSI Award of Excellence uses (response time, courtesy, accuracy, account knowledge, overall impression), on top of the spec's own metrics.
- The synthetic callers play the kinds of test calls judges place.
- Everything runs against your own P18 agent.

## The demo you show

The gate catches a broken prompt, then a scorecard per criterion over 100 calls.

## The number that answers the pain

Agreement between the judge and your own labels per criterion (20 calls), and the pass rate per criterion.

## Interview line

> Judges spend six months placing test calls; my harness places 100 overnight against the same five criteria, and I calibrated the judge against my own scores.

## Limits and guardrails

- Place test calls only to your own agent, never to a real answering service.
- The five criteria come from a member company's 2023 page, not from ATSI itself, so claim no ATSI equivalence.
