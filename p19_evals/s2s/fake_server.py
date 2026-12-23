"""A stand-in for a realtime service, on this machine only.

What it is: a WebSocket server that speaks the few events this harness uses
and refuses the mistakes a real one would refuse.
Why it exists in a voice agent: this project has no cloud account. The client
can still be tested for its bookkeeping. It proves nothing about the real
service: its speech is a tone, its timing is made up.
"""
from __future__ import annotations

import asyncio
import base64
import json

import numpy as np
from websockets.asyncio.server import serve

from p19_evals import HOST
from p19_evals.s2s.events import BYTES_PER_SAMPLE, OPENAI_RATE_HZ

CHUNK_MS = 100
TONE_HZ = 220
TURN_ENDS_MS = 500


def tone(ms: int) -> bytes:
    t = np.arange(OPENAI_RATE_HZ * ms // 1000) / OPENAI_RATE_HZ
    return (0.1 * np.sin(2 * np.pi * TONE_HZ * t) * 32767).astype("<i2").tobytes()


class FakeServer:
    """Answers response.create with `speech_ms` of tone, sent faster than real time."""

    def __init__(self, speech_ms: int = 3_000, chunks_per_send: int = 1, gap_s: float = 0.001, tool: dict | None = None):
        """`tool` is a call the pretend model makes before its first answer: {"name", "arguments"}."""
        self.tool, self.tool_outputs, self.spoke, self.quiet_ms = tool, [], False, 0
        self.speech_ms, self.chunks_per_send, self.gap_s = speech_ms, chunks_per_send, gap_s
        self.audio_ms: dict[str, int] = {}          # what was sent for each item
        self.kept_ms: dict[str, int] = {}           # what the model believes was heard
        self.errors: list[str] = []
        self.port = 0
        self._speaking: asyncio.Task | None = None

    async def __aenter__(self) -> "FakeServer":
        self._server = await serve(self._session, HOST, 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *_) -> None:
        self._server.close()
        await self._server.wait_closed()

    @property
    def url(self) -> str:
        return f"ws://{HOST}:{self.port}"

    async def _error(self, ws, message: str) -> None:
        self.errors.append(message)
        await ws.send(json.dumps({"type": "error", "error": {"type": "invalid_request_error", "message": message}}))

    async def _speak(self, ws) -> None:
        item = f"item_{len(self.audio_ms) + 1}"
        self.audio_ms[item] = 0
        status = "completed"
        try:
            while self.audio_ms[item] < self.speech_ms:
                ms = min(CHUNK_MS * self.chunks_per_send, self.speech_ms - self.audio_ms[item])
                self.audio_ms[item] += ms
                await ws.send(json.dumps({"type": "response.output_audio.delta", "item_id": item, "content_index": 0,
                                          "delta": base64.b64encode(tone(ms)).decode()}))
                await asyncio.sleep(self.gap_s)
        except asyncio.CancelledError:
            status = "cancelled"
        self.kept_ms.setdefault(item, self.audio_ms[item])
        await ws.send(json.dumps({"type": "response.done", "response": {"status": status}}))

    async def _truncate(self, ws, event: dict) -> None:
        item, end = event.get("item_id"), event.get("audio_end_ms")
        if item not in self.audio_ms:
            await self._error(ws, f"no item {item}")
        elif not isinstance(end, int) or end < 0:
            await self._error(ws, f"audio_end_ms must be a whole number of 0 or more, got {end}")
        elif end > self.audio_ms[item]:
            await self._error(ws, f"audio_end_ms {end} is beyond the {self.audio_ms[item]} ms of audio")
        else:
            self.kept_ms[item] = end
            await ws.send(json.dumps({"type": "conversation.item.truncated", "item_id": item, "content_index": 0, "audio_end_ms": end}))

    def _turn_over(self, pcm16: bytes, rate_hz: int) -> bool:
        """The simplest turn detector: sound, then half a second of digital silence."""
        if any(pcm16):
            self.spoke, self.quiet_ms = True, 0
            return False
        self.quiet_ms += len(pcm16) * 1000 // (rate_hz * BYTES_PER_SAMPLE)
        over = self.spoke and self.quiet_ms >= TURN_ENDS_MS
        self.spoke = self.spoke and not over
        return over

    async def _answer(self, ws) -> None:
        """A tool call first, when there is one. Speech otherwise."""
        if not self.tool:
            await self._speak(ws)
            return
        tool, self.tool = self.tool, None
        item = {"type": "function_call", "call_id": "call_1", "name": tool["name"], "arguments": json.dumps(tool["arguments"])}
        await ws.send(json.dumps({"type": "response.output_item.done", "item": item}))
        await ws.send(json.dumps({"type": "response.done", "response": {"status": "completed"}}))

    async def _stop(self) -> None:
        if self._speaking and not self._speaking.done():
            self._speaking.cancel()
            await asyncio.gather(self._speaking, return_exceptions=True)

    async def _session(self, ws) -> None:
        await ws.send(json.dumps({"type": "session.created", "session": {}}))
        try:
            async for raw in ws:
                event = json.loads(raw)
                kind = event.get("type")
                if kind == "session.update":
                    await ws.send(json.dumps({"type": "session.updated", "session": event["session"]}))
                elif kind == "response.create":
                    await self._stop()
                    self._speaking = asyncio.create_task(self._speak(ws))
                elif kind == "input_audio_buffer.append":
                    pcm = base64.b64decode(event["audio"])
                    if len(pcm) % BYTES_PER_SAMPLE:
                        await self._error(ws, "half a sample")
                    elif self._turn_over(pcm, OPENAI_RATE_HZ):
                        await self._stop()
                        self._speaking = asyncio.create_task(self._answer(ws))
                elif kind == "conversation.item.create":
                    self.tool_outputs.append(event["item"]["output"])
                elif kind == "response.cancel":
                    await self._stop()
                elif kind == "conversation.item.truncate":
                    await self._truncate(ws, event)
                else:
                    await self._error(ws, f"unknown event {kind}")
        finally:
            await self._stop()


class FakeGemini(FakeServer):
    """The other dialect: a setup message, camelCase, and no truncate."""

    async def _session(self, ws) -> None:
        first = json.loads(await ws.recv())
        await ws.send(json.dumps({"setupComplete": {}} if "setup" in first else {"error": "setup must come first"}))
        async for raw in ws:
            message = json.loads(raw)
            if "toolResponse" in message:
                self.tool_outputs.append(message["toolResponse"]["functionResponses"][0]["response"]["output"])
                await self._say(ws)
            elif self._turn_over(base64.b64decode(message["realtimeInput"]["audio"]["data"]), 16_000):
                if self.tool:
                    tool, self.tool = self.tool, None
                    await ws.send(json.dumps({"toolCall": {"functionCalls": [{"id": "1", "name": tool["name"], "args": tool["arguments"]}]}}))
                else:
                    await self._say(ws)

    async def _say(self, ws) -> None:
        part = {"inlineData": {"mimeType": f"audio/pcm;rate={OPENAI_RATE_HZ}", "data": base64.b64encode(tone(self.speech_ms)).decode()}}
        await ws.send(json.dumps({"serverContent": {"modelTurn": {"parts": [part]}}}))
        await ws.send(json.dumps({"serverContent": {"turnComplete": True}}))


async def forced_interruptions(times: int = 20, clamp: bool = True, seed: int = 19) -> dict:
    """The caller cuts in at a random moment. Without the clamp, a stopwatch runs on after the audio has ended."""
    from websockets.asyncio.client import connect

    from p19_evals.s2s.events import Playback, truncate
    random, matches = np.random.default_rng(seed), 0
    async with FakeServer(speech_ms=2_000) as server, connect(server.url) as ws:
        await ws.recv()
        for _ in range(times):
            playback, item = Playback(), ""
            await ws.send(json.dumps({"type": "response.create"}))
            while (event := json.loads(await ws.recv()))["type"] != "response.done":
                item = event["item_id"]
                playback.receive(item, base64.b64decode(event["delta"]))
            stopwatch_ms = int(random.integers(0, 3_000))       # one in three is past the end
            end = playback.heard_ms(item, stopwatch_ms) if clamp else stopwatch_ms
            await ws.send(json.dumps(truncate(item, end)))
            matches += json.loads(await ws.recv())["type"] == "conversation.item.truncated" and server.kept_ms[item] == min(stopwatch_ms, 2_000)
        return {"interruptions": times, "errors": len(server.errors), "right_place": matches}
