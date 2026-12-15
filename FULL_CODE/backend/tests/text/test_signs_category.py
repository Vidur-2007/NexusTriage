"""Level-1 signs and complaint category on real fit-period complaints (owner C)."""

from __future__ import annotations

from typing import Any

import pytest

from nexus.config import get_settings
from nexus.text import analyse
from tests.text.conftest import make_rec

CFG = get_settings()

SIGNS: list[tuple[str, dict[str, Any], list[str]]] = [
    ("bhaii ko abhi bhi jhatke aa rahe hain", {"age_years": 33, "sex": "M"}, ["convulsing_now"]),
    ("C/O my girl convulsing now, not stopping", {"age_years": 4}, ["convulsing_now"]),
    (
        "pillavaadiki ippudu kuda fits vastunnayi, spruha ledu",
        {"age_years": 2, "sex": "M"},
        ["convulsing_now", "unresponsive"],
    ),
    (
        "saans bahut phool rahi hai, bol nahi pa rahe, hont aur ungliyan neeli",
        {"age_years": 65, "sex": "M"},
        ["gasping_blue"],
    ),
    (
        "ye ek ghanta pehle motorcycle se gir gaya, khoon ruk nahi raha",
        {"age_years": 16, "sex": "M"},
        ["massive_bleeding"],
    ),
    (
        "inko 1 ghante se chest pain hai aur pasina aa raha hai aur haath pair thannde, pasina pasina",
        {"age_years": 80, "sex": "M"},
        ["shock"],
    ),
    ("MERI PATNI KO 4 DIN SE BUKHAR HAIN, HAATH PAIR THANDE PAD GAYE HAIN, PET DUKH RAHA HAI", {}, ["shock"]),
    (
        "madhumakkhi ke kaatne ke baad, bete ko aadha ghanta pehle shareer par pitti uchhal aayi hain, behosh ho gaya "
        "tha, saans lene mein taklif hai",
        {"age_years": 38, "sex": "M"},
        ["anaphylaxis_severe"],
    ),
    (
        "GHAR MEIN JHAGDA HUA THA USKE BAAD, 3 GHANTE PEHLE BEHEN NE KEEDE MAARNE KI DAWAI PEE LI, MUNH SE JHAAG AA "
        "RAHA HAI",
        {"age_years": 23},
        ["needs_drug_now"],
    ),
    (
        "8 ghante pehle khet mein kaam karte samay saanp ne kaata aur aankhen band ho rahi hain aur saans ukhad rahi "
        "hain",
        {"age_years": 50, "sex": "M"},
        ["needs_drug_now"],
    ),
    ("after a fight at home patient took poison unresponsive not opening eyes", {}, ["unresponsive"]),
    # Level 2 in the fit period: no sign
    ("bhaiya isko abhi abhi jhatke aaye the, bukhar aa raha hai, ek baar dekh lijiye", {"age_years": 1}, []),
    ("1 din pehle sar pe chot lagi, behosh ho gaya tha", {"age_years": 10, "sex": "M"}, []),
    ("3 ghante se saans bilkul nahi aa rahi, skh khansi h, saans meinn seeti jaisi awaaz", {}, []),
    ("mereko bichhu ne dank mara hai aur haath pair thande pad gaye hain", {}, []),
    ("after a fight at home, my son drank pesticide 1 hour ago + nausea and vomiting", {"sex": "M"}, []),
]


@pytest.mark.parametrize(("text", "kw", "signs"), SIGNS)
def test_level1_signs(text: str, kw: dict[str, Any], signs: list[str]) -> None:
    assert analyse(make_rec(text, **kw), CFG).level1_signs == signs


CATEGORIES: list[tuple[str, dict[str, Any], str, bool, str | None]] = [
    ("something fell in eye 3 hours back", {}, "eye", True, "Ophthalmology"),
    (
        "mereko door ka saaf nahi dikhta, sar bhar hai. gaon se bus mein aaye hain",
        {},
        "eye",
        True,
        "Ophthalmology",
    ),
    (
        "humko bukhar hai, pindliyon mein dard, aankhen laal hain, keechad aata hai",
        {},
        "medical",
        False,
        "General Medicine",
    ),
    (
        "mere bete ko 2 din se kaan mein dard hai, naak beh rahi h",
        {"age_years": 9, "sex": "M"},
        "ent",
        True,
        "ENT",
    ),
    (
        "10 din se balgam aata hai, zukaam hai aur gala dukh raha hai",
        {},
        "medical",
        False,
        "General Medicine",
    ),
    ("humko masoodon se khoon aata hai, daatun karte samay", {}, "dental", True, "Dental"),
    ("mujhe kutte ne kaat liya aur daant gade, khoon aaya", {}, "surgical", True, "General Surgery"),
    ("ungliyon ke beech kuhjli wlae daane", {"age_years": 15}, "skin", True, "Dermatology"),
    (
        "2 hafte se raat ko peeche khujli. gaon se bus mein aaye hain",
        {"age_years": 2},
        "medical",
        False,
        "General Medicine",
    ),
    ("main kal bathroom mein gir gayi, haddi toot gayi lagti hai", {}, "injury", True, "Orthopaedics"),
    (
        "humko 3 din se joint pain bahut h, bukhar chadh raha hain",
        {"sex": "M"},
        "medical",
        False,
        "General Medicine",
    ),
    (
        "humko 2 hafte se white discharge ho raha hai aur kamar mein dard rehta hai",
        {},
        "obg",
        True,
        "Obstetrics & Gynaecology",
    ),
    (
        "came for pregnancy check up and iron tablets, pregnancy 7 months",
        {"pregnant": "Y"},
        "obg",
        True,
        "Obstetrics & Gynaecology",
    ),
    (
        "mujhe peshab karte samay jalan hoti hain pedu mein dard hain halka bukhar hai !!",
        {},
        "medical",
        False,
        "General Medicine",
    ),
    (
        "roz sharab peete hain, chhodni hai, subah kaanpte hain, thanda pasina aa raha hai",
        {"sex": "M"},
        "psych",
        True,
        "Psychiatry",
    ),
    (
        "3 HAFTE SE THODA KAAM KARNE PAR SAANS CHADH JAATI HAI AUR PAIRON MEIN SOOJAN H",
        {"age_years": 76},
        "cardiac_stable",
        True,
        "Cardiology",
    ),
    (
        "mereko 1 mahine se chalne par saans phoolti hai aur shareer peela safed pad gaya aur chakkar aa rahe hain",
        {},
        "medical",
        False,
        "General Medicine",
    ),
    (
        "lambi khansi chal rahi hai, shaam ko halka bukhar aata h",
        {"age_years": 19},
        "chest_tb",
        True,
        "Pulmonology/Chest & TB",
    ),
    (
        "lambi khansi chal rahi hai, shaam ko halka bukhar aata h",
        {"age_years": 8},
        "chest_tb",
        False,
        "Pulmonology/Chest & TB",
    ),
    (
        "tablets over need new prescription + BP slightly high on checking",
        {"age_years": 59},
        "admin",
        False,
        "General Medicine",
    ),
    (
        "baby ko kal se bukhar chadh raha hai, kuch bhi nahi pee raha",
        {"age_years": 0, "age_months": 1},
        "medical",
        False,
        "Paediatrics",
    ),
]


@pytest.mark.parametrize(("text", "kw", "category", "locked", "hint"), CATEGORIES)
def test_category(text: str, kw: dict[str, Any], category: str, locked: bool, hint: str | None) -> None:
    a = analyse(make_rec(text, **kw), CFG)
    assert (a.complaint_category, a.specialty_locked, a.dept_hint) == (category, locked, hint)


def test_infant_is_never_locked() -> None:
    a = analyse(make_rec("baby ki aankh laal hai", age_years=0, age_months=1), CFG)
    assert a.complaint_category == "eye"
    assert (a.specialty_locked, a.dept_hint) == (False, "Paediatrics")


def test_every_hint_is_a_department() -> None:
    valid = set(CFG.departments.departments)
    cats = CFG.text["categories"]
    assert {c["dept"] for c in cats["categories"].values()} | {cats["infant_dept"]} <= valid
    assert set(cats["order"]) | {cats["default"]} == set(cats["categories"])
