"""The cost formula against sums done by hand."""
import json

import pytest

from p19_evals import cost

PRICE = {"audio_in_per_m": 10.0, "audio_out_per_m": 20.0, "audio_cached_per_m": 1.0, "text_in_per_m": 4.0, "text_cached_per_m": 0.0, "tokens_per_s_in": 10, "tokens_per_s_out": 20}


def test_two_turns_by_hand():
    call = cost.CallShape(20.0, ((5, 5, 50), (5, 5, 50)), 0)
    # turn 1: 50 new. turn 2: 50 old, then 50 said by the agent (heard at the input rate) and 50 new
    out = 2 * 100 * 20
    assert cost.speech_to_speech(call, PRICE) == pytest.approx((50 * 10 + 50 * 1 + 100 * 10 + out) / 1e6)
    assert cost.speech_to_speech(call, PRICE, cached=False) == pytest.approx((50 * 10 + 150 * 10 + out) / 1e6)


def test_a_long_call_costs_more_per_minute_without_a_cache():
    short, long = (cost.CallShape(10.0 * n, ((5, 5, 50),) * n, 0) for n in (2, 20))
    per_minute = lambda c, cached: cost.speech_to_speech(c, PRICE, cached) / c.seconds
    assert per_minute(long, False) > 3 * per_minute(short, False)


def test_every_price_names_its_page():
    prices = json.loads(cost.PRICES.read_text())
    parts = [*prices["speech_to_speech"].values(), prices["cascade"]["speech_to_text"], prices["cascade"]["text_to_speech"], *prices["cascade"]["models"].values()]
    assert prices["read_on"] == "2026-12-23" and all(p["source"].startswith("https://") for p in parts)
    assert "ESTIMATES" in cost.table([cost.CallShape(20.0, ((5, 5, 50),), 500)], prices)
