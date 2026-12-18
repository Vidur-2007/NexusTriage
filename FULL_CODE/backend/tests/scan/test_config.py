"""Paper intake form config (config/intake_form.yaml) is loaded into Settings."""

from __future__ import annotations

from nexus.config import get_settings


def test_intake_form_config_loaded() -> None:
    form = get_settings().intake_form
    assert len(form["markers"]["centers_mm"]) == 4
    assert len(form["ticks"]["problems"]["items"]) == 20
    keys = [i["key"] for g in form["ticks"].values() for i in g["items"]]
    assert len(keys) == len(set(keys)), "tick keys must be unique"
