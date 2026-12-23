"""A raw client for the Gemini Live API: 16 kHz in, 24 kHz out.

What it is: the same spoken turn as openai_ws.py, in the other dialect. There is
no truncate message here: the server says "interrupted", and the client drops
what it had not played.
Why it exists in a voice agent: two services with the same idea differ in audio
rates, in turn-taking and in who keeps the books after an interruption.
**Not run against the real service**, for the same reason as openai_ws.py.
Message names were read on ai.google.dev/api/live on 23 Dec 2026 (v1beta, preview).
"""
from __future__ import annotations

import asyncio
import base64
import json
import time
from typing import Callable

from p19_evals import HOST
from p19_evals.s2s.openai_ws import CHUNK_MS, SILENCE_S, TURN_LIMIT_S, NoCloud, Turn, key_for

URL = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
IN_RATE_HZ, OUT_RATE_HZ = 16_000, 24_000


def setup(model: str, instructions: str, tools: list[dict]) -> dict:
    declared = [{k: t[k] for k in ("name", "description", "parameters")} for t in tools]
    return {"setup": {"model": f"models/{model}", "generationConfig": {"responseModalities": ["AUDIO"]},
                      "systemInstruction": {"parts": [{"text": instructions}]}, "tools": [{"functionDeclarations": declared}], "outputAudioTranscription": {}}}


def audio(pcm16k: bytes) -> dict:
    return {"realtimeInput": {"audio": {"data": base64.b64encode(pcm16k).decode(), "mimeType": f"audio/pcm;rate={IN_RATE_HZ}"}}}


def tool_response(call_id: str, name: str, output: str) -> dict:
    return {"toolResponse": {"functionResponses": [{"id": call_id, "name": name, "response": {"output": output}}]}}


class GeminiLive:
    def __init__(self, ws, run_tool: Callable[[str, dict], str], speed: float = 1.0):
        self.ws, self.run_tool, self.speed = ws, run_tool, speed

    async def send(self, message: dict) -> None:
        await self.ws.send(json.dumps(message))

    async def start(self, model: str, instructions: str, tools: list[dict]) -> None:
        await self.send(setup(model, instructions, tools))
        if "setupComplete" not in json.loads(await asyncio.wait_for(self.ws.recv(), TURN_LIMIT_S)):
            raise RuntimeError("the server did not accept the setup")

    async def _speak(self, pcm16k: bytes) -> float:
        size = IN_RATE_HZ * CHUNK_MS // 1000 * 2
        for i in range(0, len(pcm16k), size):
            await self.send(audio(pcm16k[i:i + size]))
            await asyncio.sleep(CHUNK_MS / 1000 / self.speed)
        ended = time.monotonic()
        for _ in range(int(SILENCE_S * 1000 / CHUNK_MS)):
            await self.send(audio(bytes(size)))
            await asyncio.sleep(CHUNK_MS / 1000 / self.speed)
        return ended

    async def turn(self, pcm16k: bytes) -> Turn:
        out, speaking, first_at = Turn(), asyncio.create_task(self._speak(pcm16k)), None
        async with asyncio.timeout(TURN_LIMIT_S):
            while True:
                message = json.loads(await self.ws.recv())
                for call in message.get("toolCall", {}).get("functionCalls", []):
                    out.tools.append({"name": call["name"], "arguments": call["args"]})
                    await self.send(tool_response(call["id"], call["name"], self.run_tool(call["name"], call["args"])))
                content = message.get("serverContent", {})
                for part in content.get("modelTurn", {}).get("parts", []):
                    if "inlineData" in part:
                        first_at = first_at or time.monotonic()
                        out.pcm += base64.b64decode(part["inlineData"]["data"])
                out.text += content.get("outputTranscription", {}).get("text", "")
                if content.get("interrupted"):
                    out.pcm.clear()                 # not played yet, so nobody heard it
                if content.get("turnComplete"):
                    break
        ended = await speaking
        out.first_audio_ms = round((first_at - ended) * 1000) if first_at else None
        return out


async def connect(allowed: bool, url: str = ""):
    from websockets.asyncio.client import connect as dial
    if url:
        if not url.startswith(f"ws://{HOST}:"):
            raise NoCloud(f"a test address must be on {HOST}")
        return await dial(url, max_size=None)
    return await dial(URL, additional_headers={"x-goog-api-key": key_for("GEMINI_API_KEY", allowed)}, max_size=None)
