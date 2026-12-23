# When I'd pick each: cascade or speech to speech

One page, written 24 Dec 2026 from what was measured in this repo. No cloud model was called.

## The short answer

**For an after-hours medical line, a cascade.** The caller says "chest pain" and a rule must fire, every time, without asking a model. A cascade has text between hearing and speaking, so a rule can sit there. A speech-to-speech model has no such place.

**For talk that is itself the product, speech to speech.** Language practice, coaching, companionship. There a stiff rhythm costs more than a missed detail, and nobody gets hurt.

## What I measured

| | Cascade: P18, on this computer | Speech to speech: LFM3-Audio-2B, 4-bit, on this computer |
|---|---|---|
| Emergencies, one sentence each | 5 of 5 paged | 0 of 5 paged. It said "I need to page the nurse immediately" and called nothing |
| Tool requests, one sentence each | 11 of 12 | 7 of 20 |
| The same requests typed to the same model | | 15 of 20, and 5 of 5 emergencies |
| Four-turn bookings | not run in this form | 3 of 10 |
| First sound, one-sentence requests | | p50 3.1 s |
| First sound after a turn | p50 0.91 s, p95 1.16 s, in 100 phone calls | p50 1.0 s, p95 3.4 s, in ten conversations with no phone line |
| Work for each second of speech | not measured in this form | 2.2 to 2.4 s, so it can't hold a live call here |
| Price of a minute, an estimate from list prices | $0.020 to $0.024 | cloud models: $0.010 to $0.044 with the cache, up to $0.133 without |

**It isn't a fair race.** P18 has hand-written rules for this job. LFM3-Audio is small and had one untuned prompt. The two tool rows are not the same test either: P18 books and transfers only after its questions, so those 8 requests were not put to it. The big cloud models are much stronger, and they were not tested.

## What I'd still hold against the cascade

Its first step can blind the rest. On the phone line "My husband has chest pain" was heard as "is just pain" in every spoken try, and every rule after it saw nothing. Rules protect you only from what was written down.

## Three questions that decide it

1. **Can a mistake hurt someone?** Then you need rules between hearing and speaking. Cascade.
2. **Will someone ask what was said?** A cascade has the text it acted on. A speech-to-speech service often makes its transcript with a second model, and that can differ from what the first one understood.
3. **Is the tone the point?** Then text loses what you are paying for. Speech to speech.

If you need both, let the speech model talk and let a text model with rules approve each action. I haven't built that. It would add a wait at each action.

## Whichever you pick

- **Check the tool call, not the sentence.** A promise in speech does nothing.
- **Ask whether the cache works before you compare prices.** It changed the price of a minute about three times over.
- **Test by phone.** The worst fault here can't be seen in typed tests.
