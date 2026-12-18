"""Regenerate sample-A/B/C.jpg: the rendered paper form filled like a patient would, photographed like a phone.

Not a test. Needs macOS fonts (Bradley Hand, Devanagari MT) and ``blank.png``: the form from
``GET /api/intake-form`` screenshotted at deviceScaleFactor 3 (about 11.3 px/mm). Usage:
    python tests/scan/samples/make_samples.py <dir with blank.png>
The committed JPEGs were shrunk to 2200 px (the reader's working size), keeping C's EXIF Orientation 6.

- A: vitals 150/92, pulse 104, 37.0 C, SpO2 95, 68 kg; 58 M, family, chest pain + breathing, 2 days,
  diabetes, sugar tablets; blue ballpoint, handwriting
  in both boxes; tilted 6 degrees with perspective on a desk, warm uneven light.
- B: no vitals filled; 24 F, pregnant, walk-in, bleeding in pregnancy + fainting, 1 day; pencil;
  upside down with a shadow.
- C: no BP (child), pulse 132, 38.9 C, SpO2 97, 11 kg; 1 y 8 m M, ambulance, fits + fever + epilepsy
  ticked with crosses, Hindi handwriting; black pen;
  stored as landscape pixels with EXIF Orientation 6.
"""

from __future__ import annotations

import io
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage

from nexus.config import get_settings
from nexus.scan.layout import form_layout
from nexus.scan.reader import solve_homography

OUT = Path(sys.argv[1])
BLANK = Image.open(OUT / "blank.png").convert("RGB")
CFG = get_settings().intake_form
LAYOUT = form_layout(CFG)
PPM = BLANK.width / 210.0
HAND = "/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf"
DEVA = "/System/Library/Fonts/Supplemental/DevanagariMT.ttc"


@dataclass
class Patient:
    name: str
    ink: tuple[int, int, int]
    pencil: bool = False
    digits: dict[str, str] = field(default_factory=dict)
    choices: dict[str, str] = field(default_factory=dict)
    ticks: list[str] = field(default_factory=list)
    crosses: list[str] = field(default_factory=list)
    describe: str = ""
    medicines: str = ""
    describe_font: str = HAND


def px(v: float) -> float:
    return v * PPM


def fill_form(p: Patient, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    page = BLANK.copy()
    ink = Image.new("L", page.size, 0)  # alpha of the ink layer
    d = ImageDraw.Draw(ink)
    strength = 150 if p.pencil else 235
    width = max(2, round(px(0.35 if p.pencil else 0.45)))

    def jit(s: float = 0.15) -> float:
        return float(rng.normal(0, s))

    # Bubbles: zig-zag scribble strokes inside the circle (not a perfect disc), coverage ~85-95 %.
    to_fill = []
    for name, digits in p.digits.items():
        cols = int(CFG["digits"][name]["columns"])
        for i, ch in enumerate(digits.rjust(cols)):
            if ch != " ":
                to_fill.append(f"{name}.{i}.{ch}")
                box = LAYOUT.get(f"{name}.{i}.box")
                font = ImageFont.truetype(HAND, round(px(4.6)))
                d.text(
                    (px(box.cx + jit(0.3)), px(box.cy + jit(0.3))), ch, fill=strength, font=font, anchor="mm"
                )
    to_fill += [f"{n}.{v}" for n, v in p.choices.items()]
    for key in to_fill:
        e = LAYOUT.get(key)
        r = e.w / 2 * rng.uniform(0.82, 0.95)
        cx, cy = e.cx + jit(0.2), e.cy + jit(0.2)
        n = 11 if p.pencil else 9
        pts = []
        for k in range(n):
            y = cy - r + 2 * r * k / (n - 1)
            half = math.sqrt(max(0.0, r * r - (y - cy) ** 2)) * rng.uniform(0.8, 1.0)
            xs = (cx - half, cx + half) if k % 2 == 0 else (cx + half, cx - half)
            pts += [(px(xs[0] + jit(0.1)), px(y + jit(0.1))), (px(xs[1] + jit(0.1)), px(y + jit(0.1)))]
        d.line(pts, fill=strength, width=round(px(0.75)), joint="curve")
    # Ticks: a wobbly check that overshoots the box a little; crosses for the X-tickers.
    for key in p.ticks:
        e = LAYOUT.get(key)
        s = e.w / 2
        a = (e.cx - 0.75 * s + jit(), e.cy + 0.05 * s + jit())
        b = (e.cx - 0.1 * s + jit(), e.cy + 0.7 * s + jit())
        c = (e.cx + 1.15 * s + jit(), e.cy - 1.25 * s + jit())
        mid = ((a[0] + b[0]) / 2 + 0.2, (a[1] + b[1]) / 2)
        d.line([(px(x), px(y)) for x, y in (a, mid, b, c)], fill=strength, width=width + 1, joint="curve")
    for key in p.crosses:
        e = LAYOUT.get(key)
        s = e.w / 2 * 0.95
        for sx in (-1, 1):
            d.line(
                [
                    (px(e.cx - s + jit()), px(e.cy - sx * s + jit())),
                    (px(e.cx + s + jit()), px(e.cy + sx * s + jit())),
                ],
                fill=strength,
                width=width,
            )
    # Handwriting in the boxes.
    for box_name, text, font_path in (
        ("describe", p.describe, p.describe_font),
        ("medicines", p.medicines, HAND),
    ):
        if not text:
            continue
        x0, y0, _x1, _y1 = (float(v) for v in CFG["boxes"][box_name]["rect_mm"])
        font = ImageFont.truetype(font_path, round(px(5.2)))
        for li, line in enumerate(text.split("\n")):
            d.text((px(x0 + 4 + jit(0.4)), px(y0 + 5 + li * 8)), line, fill=strength, font=font)
    if p.pencil:  # graphite: grainy, uneven
        grain = rng.uniform(0.55, 1.0, (page.height, page.width))
        ink = Image.fromarray((np.asarray(ink, dtype=np.float64) * grain).astype(np.uint8))
    ink = ink.filter(ImageFilter.GaussianBlur(0.6))
    colour = Image.new("RGB", page.size, p.ink)
    return Image.composite(colour, page, ink)


def photograph(
    page: Image.Image,
    seed: int,
    *,
    angle: float,
    skew: float,
    scale: float,
    light: tuple[float, float],
    shadow: bool = False,
    exif_rotate: bool = False,
) -> bytes:
    rng = np.random.default_rng(seed)
    pw, ph = 3024, 4032  # 12 MP portrait phone photo
    # Desk: warm wood-ish grain.
    grain = ndimage.gaussian_filter(rng.normal(0, 1, (ph // 4, pw // 4)), (0.6, 18))
    grain = np.kron(grain, np.ones((4, 4)))[:ph, :pw]
    desk = np.stack([150 + 22 * grain, 112 + 18 * grain, 78 + 14 * grain], axis=-1)

    w, h = page.size
    k = scale * min(pw / w, ph / h)
    corners = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float64)
    dst = (corners - [w / 2, h / 2]) * k
    dst[0, 0] += skew * w * k
    dst[1, 0] -= skew * w * k
    dst[0, 1] += skew * 0.3 * h * k
    dst[1, 1] += skew * 0.3 * h * k
    a = math.radians(angle)
    rot = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    dst = dst @ rot.T + [pw / 2 + rng.uniform(-60, 60), ph / 2 + rng.uniform(-60, 60)]
    coeffs = tuple(solve_homography(dst, corners).tolist())
    warped = np.asarray(
        page.transform((pw, ph), Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC),
        dtype=np.float64,
    )
    mask = (
        np.asarray(
            Image.new("L", page.size, 255).transform((pw, ph), Image.Transform.PERSPECTIVE, coeffs),
            dtype=np.float64,
        )
        / 255
    )
    # Soft shadow of the sheet on the desk.
    drop = ndimage.gaussian_filter(np.roll(mask, (25, 18), axis=(0, 1)), 22)
    desk = desk * (1 - 0.35 * drop[..., None])
    img = warped * mask[..., None] + desk * (1 - mask[..., None])

    # Light: diagonal falloff, vignette, warm cast; optional phone shadow band.
    yy, xx = np.mgrid[0:ph, 0:pw] / np.array([ph, pw])[:, None, None]
    t = (xx + yy) / 2
    lightmap = light[0] + (light[1] - light[0]) * t
    lightmap *= 1 - 0.25 * ((xx - 0.5) ** 2 + (yy - 0.5) ** 2)
    if shadow:
        band = np.exp(-(((xx * 0.8 + yy * 0.6) - 0.62) ** 2) / 0.006)
        lightmap *= 1 - 0.42 * ndimage.gaussian_filter(band, 30)
    img = img * lightmap[..., None] * np.array([1.0, 0.97, 0.9])
    img = ndimage.gaussian_filter(img, (1.1, 1.1, 0))  # slight defocus
    img = img + rng.normal(0, 3.5, img.shape)
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")
    buf = io.BytesIO()
    if exif_rotate:
        # Phone held upright but the sensor stores landscape pixels plus EXIF Orientation 6.
        out = out.transpose(Image.Transpose.ROTATE_90)
        exif = Image.Exif()
        exif[0x0112] = 6
        out.save(buf, format="JPEG", quality=86, exif=exif)
    else:
        out.save(buf, format="JPEG", quality=86)
    return buf.getvalue()


PATIENTS = {
    "A": (
        Patient(
            "A",
            ink=(25, 45, 140),
            digits={
                "bp_systolic": "150",
                "bp_diastolic": "92",
                "pulse_bpm": "104",
                "temp_c": "370",
                "spo2_pct": "95",
                "weight_kg": "68",
                "age_years": "58",
                "days": "2",
            },
            choices={"sex": "M", "arrival_mode": "brought by family"},
            ticks=["problems.chest_pain", "problems.breathing", "conditions.diabetes", "medicines.sugar_tab"],
            describe="pain in chest since morning, sweating,\nleft arm heavy",
            medicines="atorva 10 at night",
        ),
        {"angle": -6, "skew": 0.045, "scale": 0.86, "light": (1.05, 0.78)},
    ),
    "B": (
        Patient(
            "B",
            ink=(70, 70, 75),
            pencil=True,
            digits={"age_years": "24", "days": "1"},
            choices={"sex": "F", "pregnant": "Y", "arrival_mode": "walk-in"},
            ticks=["problems.preg_bleed", "problems.fainting"],
        ),
        {"angle": 184, "skew": 0.03, "scale": 0.8, "light": (0.95, 0.85), "shadow": True},
    ),
    "C": (
        Patient(
            "C",
            ink=(20, 20, 25),
            digits={
                "pulse_bpm": "132",
                "temp_c": "389",
                "spo2_pct": "97",
                "weight_kg": "11",
                "age_years": "1",
                "age_months": "8",
                "days": "1",
            },
            choices={"sex": "M", "arrival_mode": "ambulance-referred"},
            crosses=["problems.fits", "problems.fever", "conditions.epilepsy"],
            describe="बुखार और झटके, सुबह से",
            describe_font=DEVA,
        ),
        {"angle": 3, "skew": 0.06, "scale": 0.9, "light": (0.9, 1.05), "exif_rotate": True},
    ),
}

for i, (name, (patient, shot)) in enumerate(PATIENTS.items()):
    filled = fill_form(patient, seed=10 + i)
    filled.save(OUT / f"sample-{name}-filled.png")
    (OUT / f"sample-{name}-photo.jpg").write_bytes(photograph(filled, seed=20 + i, **shot))  # type: ignore[arg-type]
    print(name, "ok")
