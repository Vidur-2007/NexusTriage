"""``render_form_html``: the blank paper intake form as one self-contained A4 HTML page (inline SVG).

Drawn from ``FormLayout`` so the reader samples exactly where the form printed: solid black corner
markers and orientation bar, thin grey outlines (0.3 mm) for bubbles, write-in boxes and tick squares so
a filled mark stands out, the digit printed faintly inside each bubble, and labels in English, Telugu and
Hindi. Style follows ``nexus/api/slip.py``: no external assets, print CSS, every text HTML-escaped.
"""

from __future__ import annotations

from html import escape
from typing import Any

from nexus.scan.layout import Element, FormLayout, form_layout

FONT_STACK = '"Nirmala UI","Noto Sans Telugu","Noto Sans Devanagari",system-ui,sans-serif'
OUTLINE = 'fill="none" stroke="#9a9a9a" stroke-width="0.3"'
CSS = """
*{box-sizing:border-box} html,body{margin:0;padding:0;background:#e9e9e9}
.page{width:210mm;height:297mm;margin:12px auto;background:#fff;box-shadow:0 1px 6px rgba(0,0,0,.25)}
svg{display:block;width:210mm;height:297mm}
.bar{position:sticky;top:0;text-align:center;padding:8px;background:#e9e9e9;font:14px system-ui,sans-serif}
button{font:inherit;padding:6px 14px;cursor:pointer}
@page{size:A4;margin:0}
@media print{.bar{display:none} html,body{background:#fff} .page{margin:0;box-shadow:none}}
"""


def _f(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _draw(e: Element) -> str:
    x0, y0, _, _ = e.box
    key = f' data-key="{escape(e.key)}"'
    if e.kind in ("marker", "bar"):
        return f'<rect{key} x="{_f(x0)}" y="{_f(y0)}" width="{_f(e.w)}" height="{_f(e.h)}" fill="#000"/>'
    if e.kind == "bubble":
        circle = f'<circle{key} cx="{_f(e.cx)}" cy="{_f(e.cy)}" r="{_f(e.w / 2)}" {OUTLINE}/>'
        if e.key.count(".") == 2:  # digit bubble: the digit printed faintly inside
            circle += (
                f'<text x="{_f(e.cx)}" y="{_f(e.cy + 0.75)}" font-size="2.1" fill="#b0b0b0" '
                f'text-anchor="middle">{escape(e.value)}</text>'
            )
        return circle
    if e.kind in ("checkbox", "digit_box", "box"):
        rx = "0.6" if e.kind == "box" else "0.3"
        return (
            f'<rect{key} x="{_f(x0)}" y="{_f(y0)}" width="{_f(e.w)}" height="{_f(e.h)}" rx="{rx}" {OUTLINE}/>'
        )
    # text: baseline = bottom of the box minus the 0.3 em descent used in layout._text
    baseline = e.box[3] - 0.3 * e.font_mm
    weight = ' font-weight="700"' if e.key.startswith(("text.title", "label.")) and not _is_alt(e) else ""
    colour = "#555" if _is_alt(e) or e.key == "text.staff_note" else "#111"
    lang = f' lang="{escape(e.lang)}"' if e.lang else ""
    return (
        f'<text{key} x="{_f(x0)}" y="{_f(baseline)}" font-size="{_f(e.font_mm)}" fill="{colour}"{weight}{lang}>'
        f"{escape(e.text)}</text>"
    )


def _is_alt(e: Element) -> bool:
    """The smaller Telugu / Hindi line under an English label."""
    return e.key.endswith((".te", ".hi"))


def render_svg(layout: FormLayout) -> str:
    body = "".join(_draw(e) for e in layout.elements)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_f(layout.page_w)}mm" height="{_f(layout.page_h)}mm" '
        f"viewBox=\"0 0 {_f(layout.page_w)} {_f(layout.page_h)}\" font-family='{FONT_STACK}'>{body}</svg>"
    )


def render_form_html(cfg: dict[str, Any]) -> str:
    """The printable blank form (one A4 page) from ``intake_form.yaml``."""
    layout = form_layout(cfg)
    title = escape(cfg["text"]["title"]["en"])
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>'
        f"<style>{CSS}</style></head><body>"
        '<div class="bar"><button onclick="window.print()">Print</button> '
        "Print at 100% scale (no &quot;fit to page&quot;) on A4.</div>"
        f'<div class="page">{render_svg(layout)}</div></body></html>'
    )
