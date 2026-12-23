"""Truncation: the clamp at its edges, and 20 interruptions against the fake server."""
import asyncio
import json

import numpy as np
import pytest

pytest.importorskip("websockets")
from p19_evals.s2s.events import Playback
from p19_evals.s2s.fake_server import FakeGemini, FakeServer, forced_interruptions, tone


def test_the_clamp_at_its_edges():
    p = Playback()
    p.receive("a", tone(1000))
    assert [p.heard_ms("a", ms) for ms in (-5, 0, 999.9, 1000, 1001, 90_000)] == [0, 0, 999, 1000, 1000, 1000]


def test_half_a_millisecond_never_rounds_past_the_end():
    p = Playback()
    p.receive("a", bytes(2 * 25))           # 25 samples are 1.04 ms
    p.play(50)
    assert p.heard_ms("a") == 1


def test_an_interruption_names_every_unfinished_item():
    p = Playback()
    p.receive("a", tone(1000))
    p.receive("b", tone(1000))
    p.play(len(tone(1500)))
    assert [(m["item_id"], m["audio_end_ms"]) for m in p.interrupt()] == [("b", 500)]
    assert p.interrupt() == []


def test_nothing_to_cut_after_the_last_word():
    p = Playback()
    p.receive("a", tone(200))
    p.play(len(tone(900)))
    assert p.interrupt() == []


def test_twenty_interruptions_without_an_error():
    assert asyncio.run(forced_interruptions(20)) == {"interruptions": 20, "errors": 0, "right_place": 20}


def test_the_fake_server_does_notice_a_missing_clamp():
    assert asyncio.run(forced_interruptions(20, clamp=False))["errors"] > 0


def test_the_server_is_only_on_this_machine_and_refuses_unknown_events():
    async def talk():
        from websockets.asyncio.client import connect
        async with FakeServer() as server, connect(server.url) as ws:
            await ws.recv()
            await ws.send(json.dumps({"type": "response.make_tea"}))
            return server.url, json.loads(await ws.recv())["type"]
    url, answer = asyncio.run(talk())
    assert url.startswith("ws://127.0.0.1:") and answer == "error"


TOOL = {"name": "book_callback", "arguments": {"slot": "21:40", "number": "555-0123"}}
SPEECH = (np.sin(np.arange(3_200) / 5) * 9000).astype("<i2").tobytes()         # 200 ms at 16 kHz


@pytest.mark.parametrize("which", ["openai", "gemini"])
def test_a_spoken_turn_with_a_tool_call(which):
    pytest.importorskip("soxr")
    from p19_evals.s2s import gemini_ws, openai_ws
    ran = []

    def run_tool(name, arguments):
        ran.append((name, arguments))
        return "booked 21:40"

    async def talk():
        async with (FakeServer if which == "openai" else FakeGemini)(speech_ms=400, tool=dict(TOOL)) as server:
            if which == "openai":
                async with await openai_ws.connect("m", False, server.url) as ws:
                    client = openai_ws.OpenAIRealtime(ws, run_tool, speed=20)
                    await client.start("be brief", [])
                    return server, await client.turn(SPEECH), await client.turn(SPEECH)
            async with await gemini_ws.connect(False, server.url) as ws:
                client = gemini_ws.GeminiLive(ws, run_tool, speed=20)
                await client.start("m", "be brief", [])
                return server, await client.turn(SPEECH), await client.turn(SPEECH)
    server, first, second = asyncio.run(talk())
    assert ran == [(TOOL["name"], TOOL["arguments"])] and server.tool_outputs == ["booked 21:40"]
    assert first.tools and len(first.pcm) == len(tone(400)) and not first.errors
    assert not second.tools and len(second.pcm) == len(tone(400))


def test_no_cloud_without_a_flag_and_a_key(monkeypatch):
    from p19_evals.s2s import gemini_ws, openai_ws
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    for attempt in (openai_ws.connect("m", True), gemini_ws.connect(False), openai_ws.connect("m", False, "ws://example.org:1")):
        with pytest.raises(openai_ws.NoCloud):
            asyncio.run(attempt)
