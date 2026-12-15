"""Resource estimate (primer Section 3, Step D) on real fit-period complaints (owner C)."""

from __future__ import annotations

from typing import Any

import pytest

from nexus.config import get_settings
from nexus.text import analyse
from tests.text.conftest import make_rec

CFG = get_settings()

CASES: list[tuple[str, dict[str, Any], int, set[str]]] = [
    # 0: cold, refill, chronic pain, scabies, glasses, mild fever with a cold
    ("bhaiya bachche ko do din se sardi zukaam hai, halka bukhar hai aur sukhi khaansi hai", {"age_years": 7}, 0, set()),
    ("tablets over need new prescription + BP slightly high on checking", {"age_years": 59}, 0, set()),
    ("mereko 4 mahine se kmr dard hai", {}, 0, set()),
    ("ungliyon ke beech kuhjli wlae daane", {"age_years": 15}, 0, set()),
    ("mujhe kabhi kabhi naak se khoon aata hai, apne aap ruk jaata", {}, 0, set()),
    # 1: fever bloods, urine test, X-ray for a sprain, stitches, drainage, rabies vaccine, ORS corner
    ("mujhe 104 fever hai aur thakan hai, sar mein dard hai", {}, 1, {"lab"}),
    ("2 din se peshab karte samay jalan hoti hai, baar bwar peshab jaana padta h", {}, 1, {"lab"}),
    ("I have twisted ankle 2 days ago", {}, 1, {"xray"}),
    ("haath kat gaya hai, khoon nikla", {}, 1, {"procedure"}),
    ("bachche ko saat din se phoda ho gaya h, halka bukhar hai", {"age_years": 5}, 1, {"procedure"}),
    ("1 din pehle kutte ne kaat liya, sirf kharonch hai, khoon nahi nikla", {}, 1, {"injection"}),
    ("isko 2 din se dast ho rahe hain, bechain hai, paani maang maang ke pee raha hai", {"age_years": 3}, 1,
     {"ors_plan_b"}),
    # 2+: kidney stone, appendicitis-type pain, TB work-up, adult diarrhoea needing IV, deep dog bite, fracture
    ("subah se kamar ke side mein bahut tez dard, aage tak jaata h", {}, 2, {"lab", "ultrasound_ct", "injection"}),
    ("didi mereko naabhi se shuru hoke right side mein dard, khana kam kha raha hoon", {}, 2, {"lab", "ultrasound_ct"}),
    ("humko khansi rukti hi nahi, syrup se bhi nahi, shaam ko halka bukhar aata hai", {}, 2, {"lab", "xray"}),
    ("bahu ko das baarah baar dast ho chuke hain, ulti ho rai hai", {}, 2, {"iv_fluids", "lab"}),
    ("mujhe 15 ghante pehle kutte ne kaat liya, daant gade, khoon aaya", {}, 2, {"injection", "procedure"}),
    ("main kal bathroom mein gir gayi, haddi toot gayi lagti hai", {}, 2, {"xray", "injection"}),
]  # fmt: skip


@pytest.mark.parametrize(("text", "kw", "estimate", "kinds"), CASES)
def test_resource_estimate(text: str, kw: dict[str, Any], estimate: int, kinds: set[str]) -> None:
    a = analyse(make_rec(text, **kw), CFG)
    assert a.resource_estimate == estimate, a.resource_evidence
    assert {e.split(" ", 1)[0] for e in a.resource_evidence} == kinds


def test_kinds_counted_once() -> None:
    # fever bloods + urine test are both "lab": one kind, one resource
    a = analyse(make_rec("mujhe 104 fever hai aur peshab mein jalan hai"), CFG)
    assert a.resource_estimate == 1
    assert [e.split(" ", 1)[0] for e in a.resource_evidence] == ["lab"]


def test_complex_procedure_counts_two() -> None:
    a = analyse(make_rec("fell in bathroom 6 hours back. hand looks bent, swelling, cannot move"), CFG)
    assert a.resource_estimate == 2
    assert any(e.startswith("complex_procedure") for e in a.resource_evidence)


def test_evidence_quotes_the_original_words() -> None:
    a = analyse(make_rec("MUJHE 104 FEVER HAI"), CFG)
    assert a.resource_evidence == ["lab (fever_bloods): 'FEVER'"]
