"""Realtime messages, and how much of a sentence the caller really heard.

What it is: builders for the OpenAI Realtime events this harness sends, and a
ledger of audio received and audio played for each spoken item.
Why it exists in a voice agent: the server sends speech faster than it is
played. When the caller interrupts, the client must say where playback
stopped. Otherwise the model believes it said things nobody heard. An end
beyond the audio that exists makes the server answer with an error.
Event names were read on the public docs page on 23 Dec 2026:
developers.openai.com/api/docs/guides/realtime-conversations
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field

OPENAI_RATE_HZ = 24_000                 # pcm16 in both directions
BYTES_PER_SAMPLE = 2


def session_update(instructions: str, tools: list[dict], voice: str = "marin") -> dict:
    pcm = {"type": "audio/pcm", "rate": OPENAI_RATE_HZ}
    return {"type": "session.update", "session": {
        "type": "realtime", "instructions": instructions, "tools": tools, "output_modalities": ["audio"],
        "audio": {"input": {"format": pcm, "turn_detection": {"type": "semantic_vad", "create_response": True, "interrupt_response": True}},
                  "output": {"format": pcm, "voice": voice}}}}


def append_audio(pcm16: bytes) -> dict:
    return {"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm16).decode()}


def tool_result(call_id: str, output: str) -> dict:
    return {"type": "conversation.item.create", "item": {"type": "function_call_output", "call_id": call_id, "output": output}}


def truncate(item_id: str, audio_end_ms: int, content_index: int = 0) -> dict:
    return {"type": "conversation.item.truncate", "item_id": item_id, "content_index": content_index, "audio_end_ms": audio_end_ms}


@dataclass
class Playback:
    """Bytes received and bytes played, for each spoken item, in the order they arrived."""
    rate_hz: int = OPENAI_RATE_HZ
    received: dict[str, int] = field(default_factory=dict)
    played: dict[str, int] = field(default_factory=dict)

    def receive(self, item_id: str, pcm16: bytes) -> None:
        self.received[item_id] = self.received.get(item_id, 0) + len(pcm16)
        self.played.setdefault(item_id, 0)

    def play(self, n_bytes: int) -> None:
        """The speaker took `n_bytes`. They belong to the oldest items first. Silence after the end counts for nobody."""
        for item in self.received:
            step = min(n_bytes, self.received[item] - self.played[item])
            self.played[item] += step
            n_bytes -= step

    def _ms(self, n_bytes: int) -> int:
        return n_bytes * 1000 // (self.rate_hz * BYTES_PER_SAMPLE)          # rounds down, never past the end

    # [S20] The clamp: never negative, never past the audio that exists.
    def heard_ms(self, item_id: str, clock_ms: float | None = None) -> int:
        """`clock_ms` is a stopwatch's guess. It is cut to the audio we have. Without it, the ledger decides."""
        end = self._ms(self.received[item_id])
        return max(0, min(int(clock_ms), end)) if clock_ms is not None else min(self._ms(self.played[item_id]), end)

    def interrupt(self) -> list[dict]:
        """One truncate for every item that was not played to its end. What is still queued is dropped."""
        cut = [i for i in self.received if self.played[i] < self.received[i]]
        messages = [truncate(i, self.heard_ms(i)) for i in cut]
        for item in cut:
            self.received[item] = self.played[item]
        return messages
