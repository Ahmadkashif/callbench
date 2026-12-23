"""LFM3-Audio on this machine, behind llama.cpp's own realtime server.

What it is: starts the server under fixed limits, and speaks to it with the
same events as openai_ws.py. Two things differ: this server has no turn
detector, so the client says when the caller has finished, and it names its
own sample rates.
Why it exists in a voice agent: it is the one speech-to-speech model here that
really runs, so it can be measured beside P18's cascade.
The model's page says the events are OpenAI's. That was not tested against OpenAI.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import signal
import socket
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Callable

from p19_evals import DATA_DIR, HOST, SEED, target
from p19_evals.judge import free_gb
from p19_evals.s2s import events
from p19_evals.s2s.openai_ws import CHUNK_MS, Turn, at_rate

SERVER = DATA_DIR / "llama-b11960" / "llama-b11960" / "llama-server"
MODEL_DIR = DATA_DIR / "lfm3-audio"
MODEL, EARS = MODEL_DIR / "LFM3-Audio-2B-Q4_K_M.gguf", MODEL_DIR / "mmproj-LFM3-Audio-2B-Q8_0.gguf"
MOST_THREADS = 4
CORES = "0-7"
NICE = "10"
CONTEXT_TOKENS = 8192
NEEDS_FREE_GB = 5.5                     # estimate before the first run: files 1.4 GB, room to work, and 3 GB to spare
START_LIMIT_S = 90.0
ANSWER_LIMIT_S = 120.0                  # it may be slower than speech on a CPU. That is a result, not a failure
MOST_TOKENS = 512


def command(port: int, threads: int) -> list[str]:
    """Local files only. Nothing here can download a model."""
    if not 1 <= threads <= MOST_THREADS:
        raise ValueError(f"1 to {MOST_THREADS} threads")
    return ["nice", "-n", NICE, "taskset", "-c", CORES, str(SERVER), "-m", str(MODEL), "--mmproj", str(EARS), "--host", HOST, "--port", str(port),
            "--threads", str(threads), "--threads-batch", str(threads), "-c", str(CONTEXT_TOKENS), "-np", "1", "--seed", str(SEED), "--offline", "--jinja"]


def free_port() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def peak_gb(pid: int) -> float:
    lines = Path(f"/proc/{pid}/status").read_text().splitlines()
    return next(int(line.split()[1]) for line in lines if line.startswith("VmHWM")) / 1e6


@contextlib.contextmanager
def server(threads: int = MOST_THREADS, log: Path = DATA_DIR / "s2s_server.log"):
    """Yields (address, pid). Not beside someone's timing window, and not without memory to spare."""
    target.free_machine(target.window_owner())
    if free_gb() < NEEDS_FREE_GB:
        raise target.NotNow(f"the audio model needs {NEEDS_FREE_GB} GB available, and there are {free_gb():.1f}")
    port = free_port()
    env = os.environ | {"LLAMA_CACHE": str(DATA_DIR / "llama-cache")}
    with log.open("w") as out:
        process = subprocess.Popen(command(port, threads), stdout=out, stderr=subprocess.STDOUT, env=env, start_new_session=True)
    try:
        _wait_until_ready(process, port, log)
        yield f"ws://{HOST}:{port}/v1/realtime", process.pid
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=20)


def _wait_until_ready(process: subprocess.Popen, port: int, log: Path) -> None:
    stop_at = time.monotonic() + START_LIMIT_S
    while time.monotonic() < stop_at:
        if process.poll() is not None:
            raise RuntimeError(f"the server stopped: {log.read_text()[-400:]}")
        with contextlib.suppress(OSError):
            if urllib.request.urlopen(f"http://{HOST}:{port}/health", timeout=2).status == 200:
                return
        time.sleep(0.5)
    raise RuntimeError(f"the server was not ready after {START_LIMIT_S:.0f} s")


class LocalRealtime:
    """One conversation. `hurry` sends audio as fast as the server takes it, for tasks where time isn't measured."""

    def __init__(self, ws, run_tool: Callable[[str, dict], str], hurry: bool = False):
        self.ws, self.run_tool, self.hurry = ws, run_tool, hurry
        self.in_hz = self.out_hz = 0

    async def send(self, event: dict) -> None:
        await self.ws.send(json.dumps(event))

    async def _event(self) -> dict:
        event = json.loads(await self.ws.recv())
        if event["type"] == "error":
            raise RuntimeError(event["error"]["message"])
        return event

    async def _until(self, kind: str) -> dict:
        while (event := await asyncio.wait_for(self._event(), ANSWER_LIMIT_S))["type"] != kind:
            pass
        return event

    async def start(self, instructions: str, tools: list[dict]) -> None:
        audio = (await self._until("session.created"))["session"]["audio"]
        self.in_hz, self.out_hz = audio["input"]["format"]["rate"], audio["output"]["format"]["rate"]
        await self.send({"type": "session.update", "session": {"type": "realtime", "instructions": instructions, "tools": tools,
                                                                "output_modalities": ["text", "audio"], "max_output_tokens": MOST_TOKENS}})
        await self._until("session.updated")

    async def _speak(self, pcm16k: bytes) -> float:
        """Returns when the last word went out. No silence follows: `commit` says that the turn is over."""
        pcm = at_rate(pcm16k, self.in_hz)
        size = self.in_hz * CHUNK_MS // 1000 * events.BYTES_PER_SAMPLE
        for i in range(0, len(pcm), size):
            await self.send(events.append_audio(pcm[i:i + size]))
            await asyncio.sleep(0 if self.hurry else CHUNK_MS / 1000)
        return time.monotonic()

    async def _response(self, out: Turn, ended: float) -> list[dict]:
        """One response, to its end. Returns the tool calls it made."""
        names, calls = {}, []
        while (event := await self._event())["type"] != "response.done":
            kind = event["type"]
            if kind == "response.output_audio.delta":
                if out.first_audio_ms is None:
                    out.first_audio_ms = round((time.monotonic() - ended) * 1000)
                out.pcm += base64.b64decode(event["delta"])
            elif kind in ("response.output_text.delta", "response.output_audio_transcript.delta"):
                out.text += event["delta"]
            elif kind == "response.output_item.added" and event["item"]["type"] == "function_call":
                names[event["item"]["id"]] = event["item"]
            elif kind == "response.function_call_arguments.done":
                item = names[event["item_id"]]
                calls.append({"call_id": item["call_id"], "name": item["name"], "raw": event["arguments"]})
        return calls

    async def turn(self, pcm16k: bytes, most_responses: int = 4) -> Turn:
        """The caller speaks once. Tools run until the model answers without one."""
        out = Turn()
        async with asyncio.timeout(ANSWER_LIMIT_S):
            ended = await self._speak(pcm16k)
            await self.send({"type": "input_audio_buffer.commit"})
            for _ in range(most_responses):
                await self.send({"type": "response.create"})
                calls = await self._response(out, ended)
                for call in calls:
                    await self.send(events.tool_result(call["call_id"], self._run(out, call)))
                if not calls:
                    break
        return out

    def _run(self, out: Turn, call: dict) -> str:
        """Arguments that are not JSON are the model's mistake. It is told, and it may try again."""
        try:
            arguments = json.loads(call["raw"])
        except json.JSONDecodeError:
            out.errors.append(f"{call['name']}: arguments are not JSON")
            return "error: the arguments were not JSON"
        out.tools.append({"name": call["name"], "arguments": arguments})
        return self.run_tool(call["name"], arguments)
