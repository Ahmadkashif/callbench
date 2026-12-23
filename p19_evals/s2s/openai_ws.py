"""A raw client for the OpenAI Realtime API, one spoken turn at a time.

What it is: sends caller audio in real time, collects speech, runs tools, and
truncates after an interruption. No SDK, so every event is visible.
Why it exists in a voice agent: this is all a framework plugin does for you.
**Not run against the real service.** This project has no cloud account. Its
tests use fake_server.py. Without a key and `--allow-cloud` it refuses to start.
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import time
from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from p19_evals import HOST
from p19_evals.s2s import events

URL = "wss://api.openai.com/v1/realtime?model={model}"
CHUNK_MS = 40
SILENCE_S = 1.5                         # sent after the caller's words, so that the server can hear the turn end
TURN_LIMIT_S = 20.0


class NoCloud(SystemExit):
    """No key, or nobody allowed it."""


def key_for(name: str, allowed: bool) -> str:
    """A cloud call costs money and sends audio away, so it takes a key and a flag."""
    if not allowed:
        raise NoCloud("cloud calls are off. They need --allow-cloud, and nothing in this project turns that on")
    if not os.environ.get(name):
        raise NoCloud(f"{name} is not set")
    return os.environ[name]


@dataclass
class Turn:
    """One answer: when it began, what was said, which tools ran."""
    first_audio_ms: float | None = None
    pcm: bytearray = field(default_factory=bytearray)
    text: str = ""
    tools: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def at_rate(pcm16k: bytes, rate_hz: int) -> bytes:
    import soxr
    audio = np.frombuffer(pcm16k, dtype="<i2").astype(np.float32) / 32768
    return (np.clip(soxr.resample(audio, 16_000, rate_hz), -1, 1) * 32767).astype("<i2").tobytes()


class OpenAIRealtime:
    def __init__(self, ws, run_tool: Callable[[str, dict], str], speed: float = 1.0):
        self.ws, self.run_tool, self.speed, self.playback = ws, run_tool, speed, events.Playback()

    async def send(self, event: dict) -> None:
        await self.ws.send(json.dumps(event))

    async def start(self, instructions: str, tools: list[dict]) -> None:
        await self._until("session.created")
        await self.send(events.session_update(instructions, tools))
        await self._until("session.updated")

    async def _until(self, kind: str) -> dict:
        while (event := json.loads(await asyncio.wait_for(self.ws.recv(), TURN_LIMIT_S)))["type"] != kind:
            if event["type"] == "error":
                raise RuntimeError(event["error"]["message"])
        return event

    async def _speak(self, pcm24k: bytes) -> float:
        """Real time, in small pieces. Returns when the last word went out. Silence follows it."""
        size = events.OPENAI_RATE_HZ * CHUNK_MS // 1000 * events.BYTES_PER_SAMPLE
        for i in range(0, len(pcm24k), size):
            await self.send(events.append_audio(pcm24k[i:i + size]))
            await asyncio.sleep(CHUNK_MS / 1000 / self.speed)
        ended = time.monotonic()
        for _ in range(int(SILENCE_S * 1000 / CHUNK_MS)):
            await self.send(events.append_audio(bytes(size)))
            await asyncio.sleep(CHUNK_MS / 1000 / self.speed)
        return ended

    # [S19] A tool call is not an answer. Send the result, ask for the next response, and keep waiting for speech.
    async def turn(self, pcm16k: bytes) -> Turn:
        out, speaking = Turn(), asyncio.create_task(self._speak(at_rate(pcm16k, events.OPENAI_RATE_HZ)))
        first_at, waiting_for_tool = None, False
        async with asyncio.timeout(TURN_LIMIT_S):
            while True:
                event = json.loads(await self.ws.recv())
                kind = event["type"]
                if kind == "response.output_audio.delta":
                    first_at = first_at or time.monotonic()
                    pcm = base64.b64decode(event["delta"])
                    self.playback.receive(event["item_id"], pcm)
                    out.pcm += pcm
                elif kind == "response.output_audio_transcript.done":
                    out.text += event["transcript"]
                elif kind == "response.output_item.done" and event["item"]["type"] == "function_call":
                    waiting_for_tool = True
                    call = {"name": event["item"]["name"], "arguments": json.loads(event["item"]["arguments"])}
                    out.tools.append(call)
                    await self.send(events.tool_result(event["item"]["call_id"], self.run_tool(call["name"], call["arguments"])))
                elif kind == "response.done" and waiting_for_tool:
                    waiting_for_tool = False
                    await self.send({"type": "response.create"})
                elif kind == "response.done":
                    break
                elif kind == "error":
                    out.errors.append(event["error"]["message"])
        ended = await speaking
        out.first_audio_ms = round((first_at - ended) * 1000) if first_at else None
        return out


async def connect(model: str, allowed: bool, url: str = ""):
    """`url` is only for the fake server, and only on this machine."""
    from websockets.asyncio.client import connect as dial
    if url:
        if not url.startswith(f"ws://{HOST}:"):
            raise NoCloud(f"a test address must be on {HOST}")
        return await dial(url, max_size=None)
    key = key_for("OPENAI_API_KEY", allowed)
    return await dial(URL.format(model=model), additional_headers={"Authorization": f"Bearer {key}"}, max_size=None)
