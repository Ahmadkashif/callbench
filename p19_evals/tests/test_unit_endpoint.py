"""The planted pauses: the truth is where the script says, and no real number is spoken."""
import re

import numpy as np

from p19_evals import endpoint


def test_thirty_conversations_with_one_stop_in_every_turn():
    assert len(endpoint.CONVERSATIONS) == 30
    assert all(len(c) == 3 and all(t.count("|") == 1 for t in c) for c in endpoint.CONVERSATIONS)
    assert all(re.search(r"\b(um|uh),", c[1]) for c in endpoint.CONVERSATIONS)
    assert len({t for c in endpoint.CONVERSATIONS for t in c}) == 90


def test_the_end_is_where_the_sound_ends():
    fake = lambda text, voice: np.ones(len(text) * 100, dtype=np.float32)
    item = endpoint.turn(3, "um", ("a", "b"), say=fake)
    assert abs(len(item["sound"]) / endpoint.RATE_HZ - item["end_s"]) < 1e-3
    assert endpoint.GAP_S[0] <= item["gap_s"] <= endpoint.GAP_S[1]
    assert endpoint.turn(3, "um", ("a", "b"), say=fake)["gap_s"] == item["gap_s"]


def test_an_answer_that_never_came_is_counted():
    rows = [{"id": "c01-pause", "cut_in": True, "wait_s": None}, {"id": "c01-um", "cut_in": False, "wait_s": 0.8}]
    s = endpoint.summary(rows)
    assert (s["cut_in"], s["never"], s["wait_p50_s"]) == (1, 1, 0.8)
    assert "1 of 2" in endpoint.table({"vad800": rows})
