"""Printable paper intake form: layout geometry and the rendered HTML (nexus/scan/layout.py, render.py)."""

from __future__ import annotations

import re
from collections.abc import Iterator
from itertools import combinations
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import get_settings
from nexus.scan import FormLayout, form_layout, render_form_html
from nexus.scan.layout import MARKER_CLEARANCE_MM, Element


@pytest.fixture(scope="module")
def cfg() -> dict[str, Any]:
    return get_settings().intake_form


@pytest.fixture(scope="module")
def layout(cfg: dict[str, Any]) -> FormLayout:
    return form_layout(cfg)


@pytest.fixture(scope="module")
def html(cfg: dict[str, Any]) -> str:
    return render_form_html(cfg)


def _overlap(a: Element, b: Element, pad: float = 0.0) -> bool:
    ax0, ay0, ax1, ay1 = a.box
    bx0, by0, bx1, by1 = b.box
    return ax0 < bx1 + pad and bx0 < ax1 + pad and ay0 < by1 + pad and by0 < ay1 + pad


def test_html_has_every_mark(html: str, cfg: dict[str, Any]) -> None:
    keys = re.findall(r'data-key="([^"]+)"', html)
    markers = [k for k in keys if k.startswith("marker.")]
    digit_bubbles = [k for k in keys if k.split(".")[0] in cfg["digits"] and re.fullmatch(r"\w+\.\d\.\d", k)]
    choice_bubbles = [k for k in keys if k.split(".")[0] in cfg["choices"] and k.count(".") == 1]
    ticks = [k for k in keys if k.split(".")[0] in cfg["ticks"] and k.count(".") == 1]
    assert len(markers) == 4
    assert len(digit_bubbles) == 10 * (6 * 3 + 3 + 2 + 2)  # 6 staff vitals/weight + age, months, days
    assert len(choice_bubbles) == 9
    assert len(ticks) == 20 + 8 + 5
    assert "label.box.describe" in keys
    assert "label.box.medicines" in keys
    assert html.count("<circle") == 250 + 9
    assert len(re.findall(r'<rect data-key="(problems|conditions|medicines)\.', html)) == 33


def test_print_css_and_escaping(html: str) -> None:
    assert "@page{size:A4;margin:0}" in html
    assert "Noto Sans Telugu" in html
    assert "Noto Sans Devanagari" in html
    assert "<script" not in html.replace('onclick="window.print()"', "")


def test_no_two_elements_overlap(layout: FormLayout) -> None:
    clashes = [(a.key, b.key) for a, b in combinations(layout.elements, 2) if _overlap(a, b)]
    assert clashes == []


def test_everything_inside_the_page(layout: FormLayout) -> None:
    outside = [
        e.key
        for e in layout.elements
        if e.box[0] < 0 or e.box[1] < 0 or e.box[2] > layout.page_w or e.box[3] > layout.page_h
    ]
    assert outside == []


def test_nothing_within_3mm_of_a_marker(layout: FormLayout) -> None:
    markers = layout.by_kind("marker")
    near = [
        (e.key, m.key)
        for e in layout.elements
        if e.kind != "marker"
        for m in markers
        if _overlap(e, m, MARKER_CLEARANCE_MM)
    ]
    assert near == []


def test_keys_are_unique_and_marks_carry_values(layout: FormLayout) -> None:
    keys = [e.key for e in layout.elements]
    assert len(keys) == len(set(keys))
    assert layout.get("age_years.1.7").value == "7"
    assert layout.get("sex.F").group == "sex"
    assert layout.get("problems.chest_pain").kind == "checkbox"


def test_vitals_come_first_with_a_decimal_point_for_temperature(
    layout: FormLayout, cfg: dict[str, Any]
) -> None:
    assert list(cfg["digits"])[:6] == [
        "bp_systolic",
        "bp_diastolic",
        "pulse_bpm",
        "temp_c",
        "spo2_pct",
        "weight_kg",
    ]
    assert layout.get("label.section.bp_systolic").text.startswith("STAFF")
    dot = layout.get("label.temp_c.dot")
    assert layout.get("temp_c.1.box").box[2] < dot.cx < layout.get("temp_c.2.box").box[0]
    # Vitals sit above everything the patient fills except their own numbers.
    assert layout.get("spo2_pct.0.9").cy < layout.get("sex.M").cy < layout.get("problems.chest_pain").cy


def test_user_text_is_escaped() -> None:
    cfg = dict(get_settings().intake_form)
    cfg["text"] = {**cfg["text"], "staff_note": "<b>bold</b> & co"}
    page = render_form_html(cfg)
    assert "&lt;b&gt;bold&lt;/b&gt; &amp; co" in page
    assert "<b>bold</b>" not in page


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "scan.db")) as c:
        yield c


def test_get_intake_form(client: TestClient) -> None:
    res = client.get("/api/intake-form")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert res.text.count('data-key="marker.') == 4
