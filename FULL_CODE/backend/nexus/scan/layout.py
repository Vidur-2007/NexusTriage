"""Where every printed element of the paper intake form goes, in millimetres on A4 (origin top-left).

Inputs: ``config/intake_form.yaml`` as a dict (``Settings.intake_form``). Output: ``FormLayout``, one flat
list of ``Element`` with a stable ``key`` (``"age_years.1.7"`` = column 1, digit 7; ``"sex.F"``;
``"problems.chest_pain"``), centre and size. ``render.py`` draws from it and the reader samples marks at
the same positions, so printer and reader never disagree. Text boxes are estimates (no font metrics
server-side): they are generous so the overlap test errs towards caution.
"""

from __future__ import annotations

import unicodedata
from typing import Any, Literal

from pydantic import BaseModel

Kind = Literal["marker", "bar", "digit_box", "bubble", "checkbox", "box", "text"]

# Font sizes in mm (SVG user units = mm).
TITLE_FS = 3.6
TITLE_ALT_FS = 2.8
NOTE_FS = 1.9
LABEL_FS = 2.4
OPTION_FS = 2.4
ALT_FS = 1.8
BUBBLE_DIGIT_FS = 2.1
LINE_GAP = 2.6  # baseline to baseline for the te / hi lines under an English label
MARKER_CLEARANCE_MM = 3.0


class Element(BaseModel):
    key: str
    kind: Kind
    cx: float
    cy: float
    w: float
    h: float
    text: str = ""
    font_mm: float = 0.0
    lang: str = ""  # "en", "te", "hi" or "" for mixed / none
    group: str = ""  # digits / choice / tick group name the mark belongs to
    value: str = ""  # what a mark means: the digit, the choice value, or the tick key

    @property
    def box(self) -> tuple[float, float, float, float]:
        """(x0, y0, x1, y1) in mm."""
        return (self.cx - self.w / 2, self.cy - self.h / 2, self.cx + self.w / 2, self.cy + self.h / 2)


class FormLayout(BaseModel):
    page_w: float
    page_h: float
    elements: list[Element]

    def by_kind(self, *kinds: Kind) -> list[Element]:
        return [e for e in self.elements if e.kind in kinds]

    def get(self, key: str) -> Element:
        for e in self.elements:
            if e.key == key:
                return e
        raise KeyError(key)


def text_width_mm(text: str, font_mm: float) -> float:
    """Generous width estimate: Latin ~0.56 em, Indic base letters ~0.75 em, combining marks ~0.2 em."""
    width = 0.0
    for ch in text:
        if unicodedata.category(ch) in {"Mn", "Mc"}:
            width += 0.2
        elif ord(ch) >= 0x0900:
            width += 0.75
        elif ch.isupper() or ch in "mwMW":
            width += 0.68
        else:
            width += 0.56
    return width * font_mm


def _text(key: str, text: str, x: float, baseline: float, font_mm: float, lang: str = "en") -> Element:
    """Left-aligned text at (x, baseline) as an element box (ascent 0.8 em, descent 0.3 em)."""
    w = text_width_mm(text, font_mm)
    top, bottom = baseline - 0.8 * font_mm, baseline + 0.3 * font_mm
    return Element(
        key=key,
        kind="text",
        cx=x + w / 2,
        cy=(top + bottom) / 2,
        w=w,
        h=bottom - top,
        text=text,
        font_mm=font_mm,
        lang=lang,
    )


def _square(key: str, kind: Kind, cx: float, cy: float, size: float, **kw: str) -> Element:
    return Element(key=key, kind=kind, cx=cx, cy=cy, w=size, h=size, **kw)


def _rect(key: str, kind: Kind, x0: float, y0: float, x1: float, y1: float) -> Element:
    return Element(key=key, kind=kind, cx=(x0 + x1) / 2, cy=(y0 + y1) / 2, w=x1 - x0, h=y1 - y0)


def _alt_lines(
    key: str, label: dict[str, str], x: float, baseline: float, font_mm: float = ALT_FS
) -> list[Element]:
    """Telugu then Hindi, one line each, under an English line whose baseline is ``baseline``."""
    out = []
    for i, lang in enumerate(("te", "hi"), start=1):
        if label.get(lang):
            out.append(
                _text(
                    f"{key}.{lang}", label[lang], x, baseline + i * LINE_GAP * font_mm / ALT_FS, font_mm, lang
                )
            )
    return out


def _header(cfg: dict[str, Any]) -> list[Element]:
    text = cfg["text"]
    bar_x1 = float(cfg["orientation_bar_mm"][2])
    els = [_text("text.title.en", text["title"]["en"], 20, 15.6, TITLE_FS)]
    alt = f"{text['title']['te']} · {text['title']['hi']}"
    els.append(_text("text.title.alt", alt, bar_x1 + 3, 15.6, TITLE_ALT_FS, ""))
    ins = text["instructions"]
    els.append(_text("text.instructions.en", ins["en"], 20, 18.9, NOTE_FS))
    els.append(_text("text.instructions.alt", f"{ins['te']} · {ins['hi']}", 20, 21.3, NOTE_FS, ""))
    return els


def _digits(cfg: dict[str, Any]) -> list[Element]:
    """The number band: per group a label, write-in boxes and a 0-9 bubble column per digit.

    A group may open a section (a header over it, e.g. the staff vitals) and may have ``decimals``: the
    last digits sit after a printed decimal point, with a little extra space for it.
    """
    lay, r = cfg["digit_layout"], float(cfg["read"]["bubble_radius_mm"])
    step, box_h = float(lay["column_step_mm"]), float(lay["box_h_mm"])
    dec_gap = float(lay.get("decimal_gap_mm", 1.8))
    els: list[Element] = []
    groups = list(cfg["digits"].items())
    last_bubble_y = float(lay["first_row_y_mm"]) + 9 * float(lay["row_step_mm"])
    for gi, (name, g) in enumerate(groups):
        x0, n, decimals = float(g["x_mm"]), int(g["columns"]), int(g.get("decimals", 0))
        # Labels may run past their own columns but stop 1.5 mm before the next group (or the band's end).
        right = float(groups[gi + 1][1]["x_mm"]) - r if gi + 1 < len(groups) else float(lay["right_mm"])
        if "section" in g:
            sec = g["section"]
            text = " · ".join(sec[k] for k in ("en", "te", "hi") if sec.get(k))
            els.append(
                _text(f"label.section.{name}", text, x0 - r, float(lay["section_y_mm"]), LABEL_FS * 0.9, "")
            )
        fs = LABEL_FS * 0.85
        fs = min(fs, (right - 1.5 - (x0 - r)) / (text_width_mm(g["label"]["en"], fs) / fs))
        els.append(_text(f"label.{name}.en", g["label"]["en"], x0 - r, float(lay["label_y_mm"]), fs))
        els += _alt_lines(f"label.{name}", g["label"], x0 - r, last_bubble_y + r + 0.6, ALT_FS)
        for i in range(n):
            cx = x0 + i * step + (dec_gap if i >= n - decimals else 0.0)
            if decimals and i == n - decimals:
                # The decimal point, centred in the gap between the boxes, on the boxes' baseline.
                gap_mid = cx - step / 2 + 0.5 - dec_gap / 2
                dot_fs = 3.0
                dot = _text(f"label.{name}.dot", ".", 0, float(lay["box_y_mm"]) + box_h, dot_fs)
                els.append(dot.model_copy(update={"cx": gap_mid}))
            els.append(
                Element(
                    key=f"{name}.{i}.box",
                    kind="digit_box",
                    cx=cx,
                    cy=float(lay["box_y_mm"]) + box_h / 2,
                    w=step - 1.0,
                    h=box_h,
                    group=name,
                )
            )
            for d in range(10):
                cy = float(lay["first_row_y_mm"]) + d * float(lay["row_step_mm"])
                els.append(_square(f"{name}.{i}.{d}", "bubble", cx, cy, 2 * r, group=name, value=str(d)))
    return els


def _choices(cfg: dict[str, Any]) -> list[Element]:
    """Pick-one groups side by side; each: English label, te · hi line, then the options stacked."""
    lay, r = cfg["choice_layout"], float(cfg["read"]["bubble_radius_mm"])
    els: list[Element] = []
    for name, g in cfg["choices"].items():
        x0, lab = float(g["x_mm"]), g["label"]
        label_y = float(lay["label_y_mm"])
        els.append(_text(f"label.{name}.en", lab["en"], x0 - r, label_y, LABEL_FS))
        alt = " · ".join(lab[k] for k in ("te", "hi") if lab.get(k))
        if alt:
            els.append(_text(f"label.{name}.alt", alt, x0 - r, label_y + LINE_GAP + 0.2, ALT_FS, ""))
        for k, opt in enumerate(g["options"]):
            cy = float(lay["first_y_mm"]) + k * float(lay["option_step_mm"])
            els.append(
                _square(
                    f"{name}.{opt['value']}", "bubble", x0, cy, 2 * r, group=name, value=str(opt["value"])
                )
            )
            tx, base = x0 + r + 1.2, cy + 0.35 * OPTION_FS - 1.2
            els.append(_text(f"opt.{name}.{opt['value']}.en", opt["en"], tx, base, OPTION_FS))
            els += _alt_lines(f"opt.{name}.{opt['value']}", opt, tx, base, ALT_FS * 0.9)
    return els


def _ticks(cfg: dict[str, Any]) -> list[Element]:
    lay, size = cfg["tick_layout"], float(cfg["read"]["checkbox_mm"])
    els: list[Element] = []
    for name, g in cfg["ticks"].items():
        y0, cols = float(g["y_mm"]), int(g["columns"])
        col_w = float(lay["column_span_mm"]) / cols
        lab = g["label"]
        els.append(
            _text(
                f"label.{name}.en",
                f"{lab['en']} · {lab['te']} · {lab['hi']}",
                float(lay["x_mm"]),
                y0 + 0.8 * LABEL_FS,
                LABEL_FS,
                "",
            )
        )
        for idx, item in enumerate(g["items"]):
            row, col = divmod(idx, cols)
            cx = float(lay["x_mm"]) + col * col_w + size / 2
            cy = y0 + 6 + row * float(g["row_step_mm"])
            els.append(
                _square(f"{name}.{item['key']}", "checkbox", cx, cy, size, group=name, value=str(item["key"]))
            )
            tx, base = cx + size / 2 + 1.4, cy + 0.35 * OPTION_FS
            els.append(_text(f"item.{name}.{item['key']}.en", item["en"], tx, base, OPTION_FS))
            els += _alt_lines(f"item.{name}.{item['key']}", item, tx, base)
    return els


def _boxes(cfg: dict[str, Any]) -> list[Element]:
    els: list[Element] = []
    labels = {
        "describe": cfg["text"].get("describe", {}),
        "medicines": cfg["text"].get("medicines_other", {}),
    }
    for name, b in cfg["boxes"].items():
        x0, y0, x1, y1 = (float(v) for v in b["rect_mm"])
        els.append(_rect(f"box.{name}", "box", x0, y0, x1, y1))
        lab = labels.get(name) or {"en": name}
        text = " · ".join(lab[k] for k in ("en", "te", "hi") if lab.get(k))
        els.append(_text(f"label.box.{name}", text, x0, y0 - 1.4, LABEL_FS, ""))
    return els


def _frame(cfg: dict[str, Any]) -> list[Element]:
    m = cfg["markers"]
    size = float(m["size_mm"])
    names = ("TL", "TR", "BL", "BR")
    els = [
        _square(f"marker.{n}", "marker", float(c[0]), float(c[1]), size)
        for n, c in zip(names, m["centers_mm"], strict=True)
    ]
    els.append(_rect("bar", "bar", *(float(v) for v in cfg["orientation_bar_mm"])))
    note = cfg["text"].get("staff_note", "")
    if note:
        y_bottom = max(float(c[1]) for c in m["centers_mm"])
        els.append(_text("text.staff_note", note, 22, y_bottom + 1.0, NOTE_FS))
    return els


def form_layout(cfg: dict[str, Any]) -> FormLayout:
    """Every printed element of the form, computed from ``intake_form.yaml`` (Section: paper form scan)."""
    els = _frame(cfg) + _header(cfg) + _digits(cfg) + _choices(cfg) + _ticks(cfg) + _boxes(cfg)
    page = cfg["page"]
    return FormLayout(page_w=float(page["width_mm"]), page_h=float(page["height_mm"]), elements=els)
