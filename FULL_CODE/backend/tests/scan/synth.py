"""Synthetic filled paper forms and "photos" of them, drawn with Pillow from the real ``FormLayout``.

Test helper only. The page is drawn at ``PPM`` pixels per mm; ``photograph`` then places it on a grey
background with rotation, perspective skew and scale, and can add uneven lighting, noise and JPEG loss.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from nexus.scan.layout import FormLayout, form_layout
from nexus.scan.reader import solve_homography

PPM = 8.0


@dataclass
class Fill:
    """What the patient marked. Digits as strings (e.g. ``{"age_years": "58"}``), right-aligned."""

    digits: dict[str, str] = field(default_factory=dict)
    choices: dict[str, str] = field(default_factory=dict)
    ticks: list[str] = field(default_factory=list)  # "group.key"
    cross_ticks: list[str] = field(default_factory=list)  # ticked with an X instead of a check
    extra_bubbles: list[str] = field(default_factory=list)  # bubble keys filled on top (double marks)
    writing: list[str] = field(default_factory=list)  # handwriting box names with scribbles


def _px(v: float) -> int:
    return round(v * PPM)


def draw_form(cfg: dict[str, Any], fill: Fill | None = None, *, markers: bool = True) -> Image.Image:
    """The filled page as a greyscale image, 8 px/mm."""
    fill = fill or Fill()
    layout: FormLayout = form_layout(cfg)
    page = Image.new("L", (_px(layout.page_w), _px(layout.page_h)), 255)
    d = ImageDraw.Draw(page)
    for e in layout.elements:
        x0, y0, x1, y1 = e.box
        box = (_px(x0), _px(y0), _px(x1), _px(y1))
        if (e.kind == "marker" and markers) or e.kind == "bar":
            d.rectangle(box, fill=0)
        elif e.kind == "bubble":
            d.ellipse(box, outline=150, width=2)
            if e.group in cfg["digits"]:
                font = ImageFont.load_default(size=_px(2.4))
                d.text((_px(e.cx), _px(e.cy)), e.value, fill=190, font=font, anchor="mm")
        elif e.kind in ("checkbox", "digit_box", "box"):
            d.rectangle(box, outline=150, width=2)
        elif e.kind == "text" and e.lang == "en" and e.text:
            font = ImageFont.load_default(size=max(8, _px(e.font_mm)))
            d.text((_px(x0), _px(e.cy)), e.text, fill=40, font=font, anchor="lm")

    to_fill: list[str] = list(fill.extra_bubbles)
    for name, digits in fill.digits.items():
        cols = int(cfg["digits"][name]["columns"])
        for i, ch in enumerate(digits.rjust(cols)):
            if ch != " ":
                to_fill.append(f"{name}.{i}.{ch}")
    to_fill += [f"{name}.{value}" for name, value in fill.choices.items()]
    rng = np.random.default_rng(7)
    for key in to_fill:
        e = layout.get(key)
        r = e.w / 2 * 0.9
        jitter = rng.uniform(-0.25, 0.25, 2)  # a pen fill, not quite centred
        cx, cy = e.cx + jitter[0], e.cy + jitter[1]
        d.ellipse((_px(cx - r), _px(cy - r), _px(cx + r), _px(cy + r)), fill=30)
    for key in fill.ticks:
        e = layout.get(key)
        s = e.w / 2
        pts = [(e.cx - 0.7 * s, e.cy), (e.cx - 0.15 * s, e.cy + 0.65 * s), (e.cx + 0.8 * s, e.cy - 0.8 * s)]
        d.line([(_px(x), _px(y)) for x, y in pts], fill=25, width=_px(0.6), joint="curve")
    for key in fill.cross_ticks:
        e = layout.get(key)
        s = e.w / 2 * 0.8
        d.line([(_px(e.cx - s), _px(e.cy - s)), (_px(e.cx + s), _px(e.cy + s))], fill=25, width=_px(0.5))
        d.line([(_px(e.cx - s), _px(e.cy + s)), (_px(e.cx + s), _px(e.cy - s))], fill=25, width=_px(0.5))
    for name in fill.writing:
        x0, y0, x1, y1 = (float(v) for v in cfg["boxes"][name]["rect_mm"])
        font = ImageFont.load_default(size=_px(4))
        d.text((_px(x0 + 4), _px(y0 + 6)), "pain since morning, sweating", fill=30, font=font)
    return page


def photograph(
    page: Image.Image,
    *,
    size: tuple[int, int] = (2000, 2600),
    angle_deg: float = 0.0,
    scale: float = 0.9,
    skew: float = 0.0,
    background: int = 120,
    lighting: tuple[float, float] | None = None,
    noise: float = 0.0,
    jpeg_quality: int | None = None,
) -> bytes:
    """Bytes of a "photo" of the page. ``skew`` pulls the top corners in (perspective, fraction of width)."""
    w, h = page.size
    bw, bh = size
    k = scale * min(bw / w, bh / h)
    corners = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float64)
    dst = (corners - [w / 2, h / 2]) * k
    dst[0, 0] += skew * w * k
    dst[1, 0] -= skew * w * k
    a = math.radians(angle_deg)
    rot = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    dst = dst @ rot.T + [bw / 2, bh / 2]
    coeffs = solve_homography(dst, corners)  # output (photo) -> input (page)
    photo = page.transform(
        (bw, bh),
        Image.Transform.PERSPECTIVE,
        tuple(coeffs.tolist()),
        Image.Resampling.BILINEAR,
        fillcolor=255,
    )
    mask = Image.new("L", page.size, 255).transform(
        (bw, bh), Image.Transform.PERSPECTIVE, tuple(coeffs.tolist()), Image.Resampling.BILINEAR, fillcolor=0
    )
    arr = np.asarray(photo, dtype=np.float64)
    m = np.asarray(mask, dtype=np.float64) / 255
    arr = arr * m + background * (1 - m)
    if lighting is not None:
        arr = arr * np.linspace(lighting[0], lighting[1], bw)[None, :]
    if noise:
        arr = arr + np.random.default_rng(3).normal(0, noise, arr.shape)
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "L")
    buf = io.BytesIO()
    if jpeg_quality is None:
        out.save(buf, format="PNG")
    else:
        out.convert("RGB").save(buf, format="JPEG", quality=jpeg_quality)
    return buf.getvalue()
