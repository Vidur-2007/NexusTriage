"""``read_form``: read a photo of the printed intake form into a draft for the nurse (offline).

Steps (numpy, scipy.ndimage, Pillow only; no network):
1. Load, apply EXIF orientation, greyscale, shrink to ``read.max_side_px``.
2. Find the four black corner markers: blur, local-contrast threshold (shadow- and desk-proof),
   connected components filtered by size,
   aspect and compactness (rotation-invariant); the extreme four, checked for A4 proportions and size.
3. Solve the homography that puts the marker centres back at their printed millimetre positions and warp
   the photo onto the whole A4 page at ``read.warp_px_per_mm`` (the page canvas, not just the area between
   the markers, so the orientation bar above the top markers is on it). Of the two corner assignments that
   fit the quad's shape (upright / upside down, or the two sideways ones) the darker bar wins.
4. Normalise lighting: darkness = 1 - pixel / background, the background being a max-filtered, blurred copy.
5. Sample every bubble and tick-box at its ``FormLayout`` position; pick-one rules for digits and choices.
6. Crop the handwriting boxes; build the draft (phrases from ``intake_form.yaml``); add warnings.

The result only pre-fills the console form. Nothing is invented: an unread field stays blank.
"""

from __future__ import annotations

import base64
import io
import logging
import math
import time
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageOps, UnidentifiedImageError
from scipy import ndimage

from nexus.scan.layout import Element, FormLayout, form_layout
from nexus.scan.models import FieldGuess, FormScan, IntakeDraft

log = logging.getLogger(__name__)

Array = NDArray[np.float64]
NO_MARKERS = "No corner markers found: photograph the whole printed form, or use the Gemini reader"
CHOICE_FIELDS = ("sex", "pregnant", "arrival_mode")


class ImageTooLargeError(ValueError):
    """The upload is over ``read.max_image_bytes``."""


# ---------------------------------------------------------------------------------------------------------
# 1. loading


def load_grey(image_bytes: bytes, max_side: int, max_bytes: int) -> Image.Image:
    """EXIF-upright greyscale image, longest side at most ``max_side``."""
    if len(image_bytes) > max_bytes:
        raise ImageTooLargeError(f"image is {len(image_bytes)} bytes; the limit is {max_bytes}")
    try:
        raw = Image.open(io.BytesIO(image_bytes))
        w, h = raw.size
        k = max_side / max(w, h)
        if k < 1:  # JPEG: decode at a reduced scale (fast on 12 MP photos), still at least max_side long
            raw.draft("L", (math.ceil(w * k), math.ceil(h * k)))
        grey = ImageOps.exif_transpose(raw).convert("L")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("not a readable image") from exc
    if max(grey.size) > max_side:
        grey.thumbnail((max_side, max_side), Image.Resampling.BILINEAR)
    return grey


# ---------------------------------------------------------------------------------------------------------
# 2. markers


def local_dark(grey: Image.Image, ratio: float) -> NDArray[np.bool_]:
    """Pixels much darker than the brightest paper around them (``pixel < ratio * local background``).

    Unlike one global threshold this survives a shadow across the page (shadowed paper stays near its
    surroundings) and any desk colour (a uniform desk is not dark relative to itself). The background is
    a max filter over about 6 % of the image, wider than a marker, computed at quarter size for speed.
    """
    arr = np.asarray(grey, dtype=np.float64)
    blurred = ndimage.gaussian_filter(arr, max(1.0, max(arr.shape) / 1500))
    small = blurred[::4, ::4]
    window = max(9, round(max(arr.shape) * 0.06 / 4))
    bg_small = ndimage.uniform_filter(ndimage.maximum_filter(small, size=window), size=window)
    bg = np.asarray(
        Image.fromarray(bg_small.astype(np.float32)).resize(grey.size, Image.Resampling.BILINEAR),
        dtype=np.float64,
    )
    dark: NDArray[np.bool_] = blurred < ratio * np.maximum(bg, 1.0)
    return dark


def find_markers(grey: Image.Image, cfg: dict[str, Any]) -> NDArray[np.float64] | None:
    """Marker centres (x, y) in image pixels, clockwise from the one nearest the image's top-left, or None.

    Which printed corner each one is gets decided later (``orient``): the photo may be sideways.
    """
    read = cfg["read"]
    dark = local_dark(grey, float(read["marker_max_ratio"]))
    labels, n = ndimage.label(dark)
    if n == 0:
        return None
    areas = np.bincount(labels.ravel())[1:]
    min_area = float(read["marker_min_area_frac"]) * dark.size
    keep: list[int] = []
    for idx, sl in enumerate(ndimage.find_objects(labels)):
        if sl is None or areas[idx] < min_area:
            continue
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if 0.6 <= w / h <= 1.6 and _compactness(labels[sl] == idx + 1) >= float(read["marker_min_fill"]):
            keep.append(idx + 1)
    if len(keep) < 4:
        return None
    kept_areas = areas[np.array(keep) - 1].astype(np.float64)
    median = float(np.median(np.sort(kept_areas)[::-1][:8]))
    keep = [k for k, a in zip(keep, kept_areas, strict=True) if 0.35 * median <= a <= 3 * median]
    if len(keep) < 4:
        return None
    centres = np.array(ndimage.center_of_mass(dark, labels, keep))[:, ::-1]  # (x, y)
    x, y = centres[:, 0], centres[:, 1]
    picks = [int(np.argmin(x + y)), int(np.argmax(x - y)), int(np.argmax(x + y)), int(np.argmax(y - x))]
    if len(set(picks)) < 4:
        return None
    quad = centres[picks]
    if not _convex(quad) or not _plausible(quad, areas[np.array(keep)[picks] - 1], cfg):
        return None
    return quad


def _plausible(quad: Array, marker_areas: NDArray[np.int64], cfg: dict[str, Any]) -> bool:
    """The quad has the printed proportions and each marker is about its printed size relative to it.

    Rejects filled bubbles, ticks or dark clutter standing in for markers when the real ones are missing.
    """
    (x0, y0), (x1, y1) = (
        np.min(cfg["markers"]["centers_mm"], axis=0),
        np.max(cfg["markers"]["centers_mm"], axis=0),
    )
    w_mm, h_mm = float(x1 - x0), float(y1 - y0)
    sides = np.linalg.norm(quad - np.roll(quad, -1, axis=0), axis=1)  # top, right, bottom, left
    a, b = (sides[0] + sides[2]) / 2, (sides[1] + sides[3]) / 2
    ratio, expected = min(a, b) / max(a, b), min(w_mm, h_mm) / max(w_mm, h_mm)
    if not 0.65 * expected <= ratio <= min(1.0, 1.35 * expected):
        return False
    px_per_mm2 = a * b / (w_mm * h_mm)
    marker_mm2 = float(cfg["markers"]["size_mm"]) ** 2
    rel = marker_areas / (marker_mm2 * px_per_mm2)
    return bool(np.all((rel >= 0.4) & (rel <= 2.5)))


def orient(grey: Image.Image, quad: Array, cfg: dict[str, Any]) -> tuple[Image.Image, float]:
    """The straightened page and its orientation-bar darkness, trying the two corner assignments that fit
    the quad's shape (upright or upside down; sideways or the other way) and keeping the darker bar."""
    sides = np.linalg.norm(quad - np.roll(quad, -1, axis=0), axis=1)
    centers = np.array(cfg["markers"]["centers_mm"], dtype=np.float64)
    portrait_page = np.ptp(centers[:, 1]) >= np.ptp(centers[:, 0])
    portrait_quad = sides[1] + sides[3] >= sides[0] + sides[2]
    shifts = (0, 2) if portrait_page == portrait_quad else (1, 3)
    pages = []
    for shift in shifts:
        cw = np.roll(quad, -shift, axis=0)  # printed TL, TR, BR, BL
        page = warp_page(grey, cw[[0, 1, 3, 2]], cfg)
        pages.append((page, bar_darkness(page, cfg)))
    return max(pages, key=lambda p: p[1])


def _compactness(blob: NDArray[np.bool_]) -> float:
    """Area / (6 (var x + var y)): 1.0 for a filled square at any rotation (about 1.05 for a disc), far lower
    for outlines, bars and text. Unlike fill of the bounding box, a tilted photo does not lower it."""
    ys, xs = np.nonzero(blob)
    spread = float(xs.var() + ys.var())
    return float(xs.size / (6.0 * spread)) if spread > 0 else 0.0


def _convex(poly: Array) -> bool:
    """Polygon (clockwise corners) is convex with a non-trivial area."""
    crosses = []
    for i in range(4):
        a, b, c = poly[i], poly[(i + 1) % 4], poly[(i + 2) % 4]
        crosses.append((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]))
    signs = np.sign(crosses)
    return bool(np.all(signs == signs[0]) and signs[0] != 0)


# ---------------------------------------------------------------------------------------------------------
# 3. homography and warp


def solve_homography(src: Array, dst: Array) -> Array:
    """The 8 coefficients (a..h) with dst = ((a x + b y + c) / (g x + h y + 1), (d x + e y + f) / (...))."""
    rows, rhs = [], []
    for (x, y), (u, v) in zip(src, dst, strict=True):
        rows.append([x, y, 1, 0, 0, 0, -x * u, -y * u])
        rows.append([0, 0, 0, x, y, 1, -x * v, -y * v])
        rhs += [u, v]
    return np.linalg.solve(np.array(rows, dtype=np.float64), np.array(rhs, dtype=np.float64))


def warp_page(grey: Image.Image, markers: Array, cfg: dict[str, Any]) -> Image.Image:
    """The photo straightened onto the whole A4 page (``warp_px_per_mm`` pixels per mm)."""
    ppm = float(cfg["read"]["warp_px_per_mm"])
    page = cfg["page"]
    size = (round(float(page["width_mm"]) * ppm), round(float(page["height_mm"]) * ppm))
    canvas_pts = np.array(cfg["markers"]["centers_mm"], dtype=np.float64) * ppm
    # PIL wants the map from output (page canvas) to input (photo) coordinates.
    coeffs = solve_homography(canvas_pts, markers)
    return grey.transform(
        size, Image.Transform.PERSPECTIVE, tuple(coeffs.tolist()), Image.Resampling.BILINEAR, fillcolor=255
    )


# ---------------------------------------------------------------------------------------------------------
# 4. lighting


def darkness_map(page: Image.Image, ppm: float) -> Array:
    """0 = paper white .. 1 = black, relative to a local background estimate (ink removed by a max filter)."""
    arr = np.asarray(page, dtype=np.float64)
    background = ndimage.maximum_filter(arr, size=max(3, round(6 * ppm)))
    background = ndimage.gaussian_filter(background, sigma=3 * ppm)
    dark = 1.0 - arr / np.maximum(background, 1.0)
    return np.asarray(np.clip(dark, 0.0, 1.0), dtype=np.float64)


def _mean_rect(dark: Array, x0: float, y0: float, x1: float, y1: float, ppm: float) -> float:
    h, w = dark.shape
    r0, r1 = max(0, round(y0 * ppm)), min(h, round(y1 * ppm))
    c0, c1 = max(0, round(x0 * ppm)), min(w, round(x1 * ppm))
    if r1 <= r0 or c1 <= c0:
        return 0.0
    return float(dark[r0:r1, c0:c1].mean())


def bar_darkness(page: Image.Image, cfg: dict[str, Any]) -> float:
    """Mean darkness inside the orientation bar (inset), lighting-normalised on a crop around it."""
    ppm = float(cfg["read"]["warp_px_per_mm"])
    x0, y0, x1, y1 = (float(v) for v in cfg["orientation_bar_mm"])
    pad = 8.0
    cx0, cy0 = max(0.0, x0 - pad), max(0.0, y0 - pad)
    crop = page.crop((round(cx0 * ppm), round(cy0 * ppm), round((x1 + pad) * ppm), round((y1 + pad) * ppm)))
    dark = darkness_map(crop, ppm)
    ix, iy = 0.1 * (x1 - x0), 0.15 * (y1 - y0)
    return _mean_rect(dark, x0 + ix - cx0, y0 + iy - cy0, x1 - ix - cx0, y1 - iy - cy0, ppm)


# ---------------------------------------------------------------------------------------------------------
# 5. marks


def _disc_mean(dark: Array, cx_mm: float, cy_mm: float, radius_mm: float, ppm: float) -> float:
    r = max(1.0, radius_mm * ppm)
    cx, cy = cx_mm * ppm, cy_mm * ppm
    h, w = dark.shape
    r0, r1 = max(0, int(cy - r)), min(h, int(cy + r) + 2)
    c0, c1 = max(0, int(cx - r)), min(w, int(cx + r) + 2)
    if r1 <= r0 or c1 <= c0:
        return 0.0
    yy, xx = np.mgrid[r0:r1, c0:c1]
    mask = (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r
    return float(dark[r0:r1, c0:c1][mask].mean()) if mask.any() else 0.0


def pick_one(scores: dict[str, float], read: dict[str, Any], what: str) -> FieldGuess:
    """Chosen option = the darkest, if it counts as a mark and beats the runner-up by ``mark_gap``."""
    mark_min, gap_min = float(read["mark_min"]), float(read["mark_gap"])
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_key, best = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    if best < mark_min:
        blank_conf = round(0.5 + 0.5 * (1 - best / mark_min), 3)  # how sure the group is blank
        return FieldGuess(value=None, confidence=blank_conf, source="none", note="not marked")
    gap = best - second
    if gap < gap_min:
        return FieldGuess(value=None, confidence=0.0, source="marks", note=f"two {what} marked")
    conf = 0.5 + 0.5 * min(1.0, (gap - gap_min) / max(1e-6, 0.5 - gap_min))
    return FieldGuess(value=best_key, confidence=round(conf, 3), source="marks")


def read_number(columns: list[FieldGuess], decimals: int = 0) -> FieldGuess:
    """Digits left to right; leading empty columns dropped; the last ``decimals`` columns follow a printed
    decimal point. Two marks in any column make the number None; gaps lower the confidence and say so."""
    for col in columns:
        if col.value is None and col.note.startswith("two "):
            return FieldGuess(
                value=None, confidence=0.0, source="marks", note=col.note.replace("options", "digits")
            )
    marked = [c for c in columns if c.value is not None]
    if not marked:
        blank_conf = min(c.confidence for c in columns)
        return FieldGuess(value=None, confidence=blank_conf, source="none", note="not marked")
    whole, frac = columns[: len(columns) - decimals], columns[len(columns) - decimals :]
    first = next((i for i, c in enumerate(whole) if c.value is not None), None)
    if first is None:
        return FieldGuess(value=None, confidence=0.0, source="marks", note="whole number not marked: check")
    note, conf = "", min(c.confidence for c in marked)
    tail = whole[first:]
    if any(c.value is None for c in tail):
        note, conf = "empty column between digits: check", conf * 0.6
    value = str(int("".join(c.value for c in tail if c.value is not None)))
    if decimals:
        frac_digits = "".join(c.value for c in frac if c.value is not None)
        if len(frac_digits) < decimals:
            note, conf = note or "decimal not marked: check", conf * 0.6
        if frac_digits:
            value = f"{value}.{frac_digits}"
    return FieldGuess(value=value, confidence=round(conf, 3), source="marks", note=note)


# ---------------------------------------------------------------------------------------------------------
# 6. crops, preview, draft


def _data_url(img: Image.Image, fmt: str, **save: Any) -> str:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **save)
    mime = "image/png" if fmt == "PNG" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _crop(page: Image.Image, rect_mm: list[float], ppm: float, pad_mm: float = 1.5) -> Image.Image:
    x0, y0, x1, y1 = rect_mm
    box = (
        round((x0 - pad_mm) * ppm),
        round((y0 - pad_mm) * ppm),
        round((x1 + pad_mm) * ppm),
        round((y1 + pad_mm) * ppm),
    )
    crop = page.crop(box)
    if crop.width > 1000:
        crop = crop.resize((1000, round(crop.height * 1000 / crop.width)), Image.Resampling.LANCZOS)
    return crop


def _has_writing(dark: Array, rect_mm: list[float], ppm: float) -> bool:
    x0, y0, x1, y1 = rect_mm
    h, w = dark.shape
    inner = dark[
        max(0, round((y0 + 1.5) * ppm)) : min(h, round((y1 - 1.5) * ppm)),
        max(0, round((x0 + 1.5) * ppm)) : min(w, round((x1 - 1.5) * ppm)),
    ]
    return bool(inner.size and (inner > 0.35).mean() > 0.004)


def build_draft(
    fields: dict[str, FieldGuess], ticked: dict[str, list[str]], cfg: dict[str, Any], lang: str = "en"
) -> IntakeDraft:
    """The console form's fields from the marks; blank when unread. Each text field is worded in ``lang``
    only when every ticked item in it has a ``phrase_<lang>`` (one triage reads exactly like the English):
    a mix of scripts can hide a red flag, so otherwise the whole field stays English."""
    items: dict[str, dict[str, Any]] = {}
    for group in cfg["ticks"].values():
        for item in group["items"]:
            items[str(item["key"])] = item
    picked: dict[str, list[dict[str, Any]]] = {
        "problems": [],
        "complaint": [],
        "conditions": [],
        "medications": [],
    }
    for group, keys in ticked.items():
        for key in keys:
            picked["problems" if group == "problems" else str(items[key]["target"])].append(items[key])
    days = fields.get("days", FieldGuess()).value

    def words(*targets: str) -> tuple[list[str], dict[str, str]]:
        chosen = [i for t in targets for i in picked[t]]
        use = lang if all(f"phrase_{lang}" in i for i in chosen) else "en"
        key = "phrase" if use == "en" else f"phrase_{use}"
        texts = [str(i[key]) for i in chosen]
        return texts, cfg["duration"].get(use, cfg["duration"]["en"])

    texts, duration = words("problems", "complaint")
    problems, extra = texts[: len(picked["problems"])], texts[len(picked["problems"]) :]
    complaint = ", ".join(problems)
    if complaint and days is not None:
        n = int(days)
        when = duration["today"] if n == 0 else duration["one"] if n == 1 else duration["many"].format(n=n)
        complaint += f" {when}"
    complaint = ", ".join(p for p in [complaint, *extra] if p)

    # Marked fields named like the intake fields (age, sex, vitals, weight, ...) go straight in.
    marked = {n: g.value for n, g in fields.items() if g.value is not None and n in IntakeDraft.model_fields}
    return IntakeDraft(
        **marked,
        chief_complaint=complaint,
        known_conditions=", ".join(words("conditions")[0]),
        current_medications=", ".join(words("medications")[0]),
    )


def _warnings(fields: dict[str, FieldGuess], ticked: dict[str, list[str]], cfg: dict[str, Any]) -> list[str]:
    out: list[str] = []
    digits: dict[str, Any] = cfg["digits"]
    vitals = [v for v in cfg.get("digit_vitals", []) if v in digits]
    missing = [v for v in vitals if fields[v].value is None and not fields[v].note.startswith("two ")]
    if vitals and len(missing) == len(vitals):
        out.append("No vitals on the form: measure them before triage")
    elif missing:
        out.append("Not on the form: " + ", ".join(digits[v]["label"]["en"] for v in missing) + ": measure")
    for name, g in digits.items():
        value = fields[name].value
        if value is not None and "range" in g:
            lo, hi = (float(x) for x in g["range"])
            if not lo <= float(value) <= hi:
                out.append(f"{g['label']['en']} read as {value}: outside {lo:g}-{hi:g}, check")
    age = fields["age_years"].value
    months = fields["age_months"].value
    sex, pregnant = fields["sex"].value, fields["pregnant"].value
    if months is not None and age is not None and int(age) >= 2:
        out.append("Months filled for a patient aged 2 or more: check age and months")
    if pregnant is not None:
        if sex == "M":
            out.append("Pregnancy marked for a male patient: check sex and pregnancy")
        elif age is not None and not 15 <= int(age) <= 49:
            out.append(f"Pregnancy marked at age {age} (form asks women 15-49): check")
    for name, guess in fields.items():
        if guess.note.startswith("two "):
            out.append(f"{name.replace('_', ' ')}: {guess.note}; ask the patient")
    if not ticked.get("problems"):
        out.append("Nothing ticked under problems: ask the patient what the problem is")
    return out


# ---------------------------------------------------------------------------------------------------------


def _read_marks(
    dark: Array, layout: FormLayout, cfg: dict[str, Any]
) -> tuple[dict[str, FieldGuess], dict[str, list[str]]]:
    read, ppm = cfg["read"], float(cfg["read"]["warp_px_per_mm"])
    r = float(read["bubble_radius_mm"]) * float(read["sample_radius_frac"])
    bubbles: dict[str, list[Element]] = {}
    for e in layout.by_kind("bubble"):
        bubbles.setdefault(e.group, []).append(e)

    fields: dict[str, FieldGuess] = {}
    for name, g in cfg["digits"].items():
        cols: dict[int, dict[str, float]] = {}
        for e in bubbles.get(name, []):
            col = int(e.key.split(".")[1])
            cols.setdefault(col, {})[e.value] = _disc_mean(dark, e.cx, e.cy, r, ppm)
        guesses = [pick_one(cols[c], read, "options") for c in sorted(cols)]
        fields[name] = read_number(guesses, int(g.get("decimals", 0)))
    for name in CHOICE_FIELDS:
        scores = {e.value: _disc_mean(dark, e.cx, e.cy, r, ppm) for e in bubbles.get(name, [])}
        fields[name] = pick_one(scores, read, "choices")

    # A tick is a thin stroke: the share of the box interior covered by real ink separates ticked from
    # empty far better than mean darkness (pencil included). The inset keeps the printed outline out.
    tick_min, ink, inner = float(read["tick_min"]), float(read["tick_ink"]), 0.4 * float(read["checkbox_mm"])
    ticked: dict[str, list[str]] = {}
    h, w = dark.shape
    for e in layout.by_kind("checkbox"):
        r0, r1 = max(0, round((e.cy - inner) * ppm)), min(h, round((e.cy + inner) * ppm))
        c0, c1 = max(0, round((e.cx - inner) * ppm)), min(w, round((e.cx + inner) * ppm))
        cell = dark[r0:r1, c0:c1]
        if cell.size and float((cell >= ink).mean()) >= tick_min:
            ticked.setdefault(e.group, []).append(e.value)
    return fields, ticked


def _tick_labels(ticked: dict[str, list[str]], cfg: dict[str, Any]) -> dict[str, dict[str, str]]:
    """The printed label of each ticked item in every language, keyed "group.key"."""
    out: dict[str, dict[str, str]] = {}
    for group, keys in ticked.items():
        items = {str(i["key"]): i for i in cfg["ticks"][group]["items"]}
        for key in keys:
            item = items.get(key, {})
            out[f"{group}.{key}"] = {lang: str(item[lang]) for lang in ("en", "hi", "te") if lang in item}
    return out


def read_form(image_bytes: bytes, cfg: dict[str, Any], lang: str = "en") -> FormScan:
    """Read a photo of the printed form (paper form scan, offline reader). Raises ValueError if unreadable.

    ``lang`` is the console's language: the draft's ticked phrases are worded in it where triage allows."""
    start = time.perf_counter()
    read = cfg["read"]
    grey = load_grey(image_bytes, int(read["max_side_px"]), int(read["max_image_bytes"]))
    quad = find_markers(grey, cfg)
    if quad is None:
        log.info("scan: no markers (%.0f ms)", (time.perf_counter() - start) * 1000)
        return FormScan(template_found=False, warnings=[NO_MARKERS])

    ppm = float(read["warp_px_per_mm"])
    page, bar = orient(grey, quad, cfg)
    dark = darkness_map(page, ppm)
    warnings: list[str] = []
    if bar < float(read["bar_min_darkness"]):
        warnings.append("Orientation bar not found: check the page was read the right way up")

    layout = form_layout(cfg)
    fields, ticked = _read_marks(dark, layout, cfg)
    crops: dict[str, str] = {}
    unread_boxes: list[str] = []
    for name, box in cfg["boxes"].items():
        rect = [float(v) for v in box["rect_mm"]]
        crops[name] = _data_url(_crop(page, rect, ppm), "PNG", optimize=True)
        if _has_writing(dark, rect, ppm):
            unread_boxes.append(name)
    warnings += _warnings(fields, ticked, cfg)
    if unread_boxes:
        warnings.append(f"Handwriting in {', '.join(unread_boxes)} not read: check the boxes in the photo")

    preview = page.copy()
    preview.thumbnail((420, 600), Image.Resampling.BILINEAR)
    scan = FormScan(
        template_found=True,
        fields=fields,
        ticked=ticked,
        tick_labels=_tick_labels(ticked, cfg),
        draft=build_draft(fields, ticked, cfg, lang),
        crops=crops,
        page_preview=_data_url(preview, "JPEG", quality=70),
        warnings=warnings,
    )
    log.info(
        "scan: read in %.0f ms (%d ticked)",
        (time.perf_counter() - start) * 1000,
        sum(map(len, ticked.values())),
    )
    return scan
