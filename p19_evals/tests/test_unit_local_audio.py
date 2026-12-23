"""The client for the local audio model, on a small scripted server. The model itself is not run here."""
import asyncio
import base64
import json

import pytest

pytest.importorskip("websockets")
pytest.importorskip("soxr")
from p19_evals import target
from p19_evals.s2s import local_audio

HZ_IN, HZ_OUT = 16_000, 24_000


async def _scripted(ws, got: list):
    """A tool call after the first response.create, speech after the second."""
    say = lambda **event: ws.send(json.dumps(event))
    rate = lambda hz: {"format": {"type": "audio/pcm", "rate": hz}}
    await say(type="session.created", session={"audio": {"input": rate(HZ_IN), "output": rate(HZ_OUT)}})
    asked = 0
    async for text in ws:
        event = json.loads(text)
        got.append(event)
        if event["type"] == "session.update":
            await say(type="session.updated", session={})
        if event["type"] != "response.create":
            continue
        asked += 1
        if asked == 1:
            await say(type="response.output_item.added", item={"type": "function_call", "id": "i1", "call_id": "c1", "name": "search_kb"})
            await say(type="response.function_call_arguments.done", item_id="i1", arguments='{"question": "hours"}')
        else:
            await say(type="response.output_text.delta", delta="We open at eight.")
            await say(type="response.output_audio.delta", item_id="i2", delta=base64.b64encode(bytes(480)).decode())
        await say(type="response.done", response={"status": "completed"})


def test_a_turn_with_a_tool_ends_with_commit_and_no_silence():
    from websockets.asyncio.client import connect
    from websockets.asyncio.server import serve
    got, ran = [], []

    async def talk():
        async with serve(lambda ws: _scripted(ws, got), local_audio.HOST, 0) as server:
            async with connect(f"ws://{local_audio.HOST}:{server.sockets[0].getsockname()[1]}") as ws:
                client = local_audio.LocalRealtime(ws, lambda name, args: ran.append((name, args)) or "8 to 5", hurry=True)
                await client.start("Be brief.", [])
                return client.out_hz, await client.turn(bytes(6_400))
    hz, out = asyncio.run(talk())
    assert hz == HZ_OUT and out.text == "We open at eight." and len(out.pcm) == 480 and out.first_audio_ms >= 0
    assert ran == [("search_kb", {"question": "hours"})] and out.tools == [{"name": "search_kb", "arguments": {"question": "hours"}}]
    assert sum(len(base64.b64decode(e["audio"])) for e in got if e["type"] == "input_audio_buffer.append") == 6_400
    order = [e["type"] for e in got if e["type"] != "input_audio_buffer.append"]
    assert order == ["session.update", "input_audio_buffer.commit", "response.create", "conversation.item.create", "response.create"]


def test_the_server_can_only_load_local_files_on_this_machine():
    words = local_audio.command(9000, 4)
    assert words[words.index("--host") + 1] == "127.0.0.1" and "--offline" in words
    assert not {"-hf", "--hf-repo", "-mu", "--model-url"} & set(words)
    assert words[words.index("--threads") + 1] == "4"
    with pytest.raises(ValueError):
        local_audio.command(9000, 8)


def test_it_stays_out_of_other_peoples_windows(monkeypatch):
    monkeypatch.setattr(target, "window_owner", lambda *_: "worker-3")
    with pytest.raises(target.NotNow):
        with local_audio.server():
            pass


def test_broken_arguments_are_the_models_mistake():
    client, out = local_audio.LocalRealtime(None, lambda *_: "never"), local_audio.Turn()
    assert client._run(out, {"name": "search_kb", "raw": "{question"}).startswith("error")
    assert out.errors and not out.tools
