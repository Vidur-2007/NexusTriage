"""Hand-written regional-language forms (config/text/translations.yaml, owner C) reach the flags."""

from __future__ import annotations

from typing import Any

import pytest

from nexus.config import get_settings
from nexus.text import analyse
from nexus.text.context_rules import register
from nexus.text.lexicon import new_vocabulary
from tests.text.conftest import make_rec

CFG = get_settings()

# Constructed complaints in the style of the pack (none of these wordings occur in the fit period).
CASES: list[Any] = [
    ("RF_POISONING", "naa thammudu 1 ganta mundu purugula mandu taagadu, vaanthulu", {}),
    ("RF_POISONING", "amar chhele idur marar bish kheyechhe", {}),
    ("RF_POISONING", "en paiyan poochi marundhu kudichittaan, vaandhi", {}),
    ("RF_POISONING", "majhya mulane kitaknashak pyayla", {}),
    ("RF_POISONING", "bete ne chuhe maarne ki dawai kha li", {}),
    ("RF_SEIZURE", "en ponnukku valippu vandhuchu", {}),
    ("RF_STROKE_SIGNS", "en appavukku vaai kooninuduchu", {}),
    ("RF_STROKE_SIGNS", "babar mukh benke gechhe", {}),
    ("RF_SUICIDAL", "naaku chachipovalani undi", {}),
    ("RF_SUICIDAL", "मैं जीना नहीं चाहता", {}),
    ("RF_TRAUMA_MAJOR", "maa naanna ki lorry gudhindi", {}),
    ("RF_SCORPION_STING", "majhya bahinila vinchu chavla, ghaam yetoy", {}),
    ("RF_PREGNANCY_BLEEDING", "amar 6 maser bou, rokto jachhe", {"pregnant": "Y"}),
    ("RF_BURNS_MAJOR", "majhya bhavacha chehra bhajla", {}),
    ("RF_EYE_EMERGENCY", "kantlo sunnam padindi", {}),
    ("RF_SEVERE_DEHYDRATION", "majhya mulala julab hot aahet, dole khol gele", {"age_years": 4}),
]


@pytest.mark.parametrize(("code", "text", "record"), CASES)
def test_translated_phrase_fires(code: str, text: str, record: dict[str, Any]) -> None:
    codes = {f.code for f in analyse(make_rec(text, **record), CFG).flags}
    assert code in codes, (text, codes)


def test_unknown_concept_is_rejected() -> None:
    text = dict(CFG.text, translations={"concepts": {"no_such_concept": {"en": ["x"]}}})
    with pytest.raises(KeyError, match="no_such_concept"):
        new_vocabulary(CFG.model_copy(update={"text": text}))


def test_unknown_code_or_route_is_rejected() -> None:
    for extra, name in (
        ({"RF_NOPE": {"main": ["x"]}}, "RF_NOPE"),
        ({"RF_SNAKEBITE": {"nope": ["x"]}}, "nope"),
    ):
        cfg = CFG.model_copy(update={"text": dict(CFG.text, translations={"codes": extra})})
        with pytest.raises(KeyError, match=name):
            register(new_vocabulary(cfg), cfg)
