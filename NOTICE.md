# Third-party material

The code and docs in this repo are MIT-licensed (see `LICENSE`). No audio, dataset or model is committed. Everything below is downloaded to `data/`, which is ignored by git.

## Models and programs used, not committed

| What | Used for | Licence |
|---|---|---|
| Qwen3-4B, Q4_K_M | The judge | Apache-2.0 |
| LFM3-Audio-2B, Q4_K_M, by Liquid AI | The speech-to-speech model | LFM Open License. Free for commercial use only below 10 million dollars of yearly revenue. Read it before you use the model in a business |
| Smart Turn v3.2, int8, by Pipecat | One of the end-of-turn models in the pause test | BSD-2-Clause |
| llama.cpp, build b11960 | Serves LFM3-Audio on this machine | MIT |

The agent under test is P18 (`Ahmadkashif/warmpass`). Its own models are listed in its own notice.

## Sounds

- Callers and the agent are synthetic Kokoro voices. No real person was recorded.
- Background noise in some calls comes from the DEMAND recordings, CC BY-SA 3.0. No noise clip is in this repo. If audio with that noise is published in the deck, it is credited there under the same licence.

## Telemetry

onnxruntime 1.31.1 can send usage events to Microsoft. `./vl` sets `ORT_DISABLE_TELEMETRY=1`, which stops it. Runs made before 23 Dec 2026, 22:31 didn't have that setting.

## People and numbers

Every name, patient and call is invented. Phone numbers are from the fictional range 555-0100 to 555-0199.
