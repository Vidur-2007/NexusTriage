"""Self-registration kiosk (F16): choices from the paper-form config, drafts for the nurse, urgent picks.

The kiosk never triages and never shows a level. It collects what the patient can say (age, sex, who is
speaking, problem chips, "anything else") so the nurse spends the triage minute on vitals. Problem chips,
their en/te/hi labels and the phrases written into the complaint all come from ``config/intake_form.yaml``
(the same items as the paper form); the complaint is worded by the paper-form reader's ``build_draft`` so a
kiosk draft reads exactly like a scanned form (Hindi phrases only where triage reads them like English).

An urgent pick (``kiosk.yaml urgent_items``) tells the patient to go to the nurse desk now; the API
publishes ``kiosk.urgent`` for staff screens. Drafts are ``feature_records(kind=kiosk_draft)`` with a code
("K-17", per day), open until a nurse loads one (``consumed``) or ``draft_ttl_min`` passes.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from nexus.audit import append_entry
from nexus.config import Settings
from nexus.db import Database
from nexus.db.queue import Actor, QueueError
from nexus.db.records import FeatureRecord, add_record, get_record, list_records, update_record
from nexus.features.l2._config import feature_config
from nexus.features.l2.consent import record_consent
from nexus.scan.models import FieldGuess, IntakeDraft
from nexus.scan.reader import build_draft

DRAFT_KIND = "kiosk_draft"
Lang = Literal["en", "hi", "te"]
LANGS: tuple[Lang, ...] = ("te", "hi", "en")  # the order the kiosk offers them
_lock = threading.Lock()  # two nurses picking the same draft: one gets it, the other a 409


class KioskConfig(BaseModel):
    enabled: bool = True
    urgent_items: list[str] = Field(default_factory=list)
    draft_ttl_min: float = 120
    idle_reset_s: int = 60
    other_max_chars: int = 300


class Label(BaseModel):
    en: str
    te: str
    hi: str


class ProblemOption(BaseModel):
    key: str = Field(description="intake_form.yaml ticks.problems item key")
    label: Label
    urgent: bool


class ChoiceOption(BaseModel):
    value: str
    label: Label


class KioskOptions(BaseModel):
    languages: list[Lang]
    problems: list[ProblemOption]
    sex: list[ChoiceOption]
    age_range: tuple[int, int]
    idle_reset_s: int
    other_max_chars: int


class DraftIn(BaseModel):
    lang: Lang
    age_years: int = Field(ge=0, le=120)
    sex: Literal["M", "F", "Other"]
    speaker: Literal["self", "family"] = Field(description="who is answering: the patient or a relative")
    problems: list[str] = Field(default_factory=list, description="problem keys from GET /api/kiosk/options")
    other_text: str = Field(default="", description="typed or dictated; the nurse reads it")
    consent: bool = Field(default=False, description="F43 placeholder: not enforced yet")


class Receipt(BaseModel):
    """What the kiosk shows: the code and whether to go to the desk now. Never a level."""

    id: int
    code: str
    urgent: bool


class KioskDraft(BaseModel):
    """An open draft as the nurse's console lists it."""

    id: int
    code: str
    status: str
    created_at: datetime
    lang: Lang
    speaker: str
    problems: list[str]
    problem_labels: list[str] = Field(description="English labels, in pick order")
    urgent: list[str]
    other_text: str
    consent: bool = Field(default=False, description="F43: the patient ticked the consent line on the kiosk")
    draft: IntakeDraft = Field(description="console form fields; vitals blank (the nurse measures them)")


def kiosk_config(cfg: Settings) -> KioskConfig:
    """``config/features/kiosk.yaml``."""
    return KioskConfig.model_validate(feature_config(cfg, "kiosk", {}))


def _problem_items(cfg: Settings) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = cfg.intake_form["ticks"]["problems"]["items"]
    return items


def unknown_urgent(cfg: Settings) -> list[str]:
    """``urgent_items`` that are not problem keys in ``intake_form.yaml`` (should be empty)."""
    keys = {str(i["key"]) for i in _problem_items(cfg)}
    return [k for k in kiosk_config(cfg).urgent_items if k not in keys]


def kiosk_options(cfg: Settings) -> KioskOptions:
    """The kiosk's choices, built from ``intake_form.yaml`` (problem chips, sex) and ``kiosk.yaml``."""
    kc = kiosk_config(cfg)
    urgent = set(kc.urgent_items)
    problems = [
        ProblemOption(
            key=str(i["key"]), label=Label(en=i["en"], te=i["te"], hi=i["hi"]), urgent=i["key"] in urgent
        )
        for i in _problem_items(cfg)
    ]
    sex = [
        ChoiceOption(value=str(o["value"]), label=Label(en=o["en"], te=o["te"], hi=o["hi"]))
        for o in cfg.intake_form["choices"]["sex"]["options"]
    ]
    return KioskOptions(
        languages=list(LANGS), problems=problems, sex=sex, age_range=(0, 120),
        idle_reset_s=kc.idle_reset_s, other_max_chars=kc.other_max_chars,
    )  # fmt: skip


def urgent_picks(problems: list[str], cfg: Settings) -> list[str]:
    """The picked problem keys that send the patient to the nurse desk now, in pick order."""
    urgent = set(kiosk_config(cfg).urgent_items)
    return [p for p in problems if p in urgent]


def to_draft(body: DraftIn, cfg: Settings) -> IntakeDraft:
    """Console form fields from the kiosk answers, worded like a scanned paper form; vitals blank.

    "Who is speaking: family" suggests arrival "brought by family", otherwise "walk-in"; the console rings
    it for the nurse to check.
    """
    fields = {
        "age_years": FieldGuess(value=str(body.age_years), confidence=1.0, source="marks"),
        "sex": FieldGuess(value=body.sex, confidence=1.0, source="marks"),
        "arrival_mode": FieldGuess(
            value="brought by family" if body.speaker == "family" else "walk-in",
            confidence=0.6,
            source="marks",
        ),
    }
    draft = build_draft(fields, {"problems": list(body.problems)}, cfg.intake_form, lang=body.lang)
    other = body.other_text.strip()
    if other:
        draft.chief_complaint = "; ".join(p for p in (draft.chief_complaint, other) if p)
    return draft


def _validate(body: DraftIn, cfg: Settings) -> None:
    keys = {str(i["key"]) for i in _problem_items(cfg)}
    bad = [p for p in body.problems if p not in keys]
    if bad:
        raise QueueError(422, f"unknown problem keys: {', '.join(bad)}")
    if len(set(body.problems)) != len(body.problems):
        raise QueueError(422, "a problem is picked twice")
    if len(body.other_text) > kiosk_config(cfg).other_max_chars:
        raise QueueError(
            422, f"'anything else' is longer than {kiosk_config(cfg).other_max_chars} characters"
        )


def _next_code(db: Database, now: datetime) -> str:
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return f"K-{len(list_records(db, DRAFT_KIND, since=midnight)) + 1}"


def create_draft(db: Database, body: DraftIn, cfg: Settings, actor: Actor) -> Receipt:
    """Store a kiosk draft (status ``open``) and audit it as ``kiosk_draft`` (code and problem keys only).

    Raises ``QueueError`` 422 for unknown or repeated problem keys or a too long "anything else".
    """
    _validate(body, cfg)
    now = datetime.now()
    urgent = urgent_picks(body.problems, cfg)
    with _lock:  # codes are counted from today's drafts: two kiosks at once must not share one
        code = _next_code(db, now)
        payload = {
            "code": code, "lang": body.lang, "speaker": body.speaker, "problems": body.problems,
            "urgent": urgent, "other_text": body.other_text.strip(), "consent": body.consent,
            "age_years": body.age_years, "sex": body.sex, "draft": to_draft(body, cfg).model_dump(),
        }  # fmt: skip
        rec = add_record(db, DRAFT_KIND, payload, status="open")
    reason = f"{code}: {', '.join(body.problems) or 'no problem picked'}" + (" (urgent)" if urgent else "")
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action="kiosk_draft", actor_role=actor.role, reason=reason,
            config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip
    record_consent(db, "", body.consent, "kiosk", actor, kiosk_code=code)  # F43: stored and audited
    return Receipt(id=rec.id, code=code, urgent=bool(urgent))


def _labels(cfg: Settings) -> dict[str, str]:
    return {str(i["key"]): str(i["en"]) for i in _problem_items(cfg)}


def _out(rec: FeatureRecord, cfg: Settings) -> KioskDraft:
    p, labels = rec.payload, _labels(cfg)
    problems = [str(k) for k in p.get("problems", [])]
    return KioskDraft(
        id=rec.id, code=str(p["code"]), status=rec.status, created_at=rec.created_at, lang=p["lang"],
        speaker=str(p.get("speaker", "")), problems=problems, problem_labels=[labels.get(k, k) for k in problems],
        urgent=[str(k) for k in p.get("urgent", [])], other_text=str(p.get("other_text", "")), consent=bool(p.get("consent")),
        draft=IntakeDraft.model_validate(p.get("draft", {})),
    )  # fmt: skip


def open_drafts(db: Database, cfg: Settings, now: datetime) -> list[KioskDraft]:
    """Open drafts younger than ``draft_ttl_min`` (wall clock), urgent first, then oldest first."""
    since = now - timedelta(minutes=kiosk_config(cfg).draft_ttl_min)
    drafts = [_out(r, cfg) for r in list_records(db, DRAFT_KIND, status="open", since=since)]
    return sorted(drafts, key=lambda d: (not d.urgent, d.created_at))


def consume_draft(db: Database, draft_id: int, cfg: Settings, actor: Actor) -> KioskDraft:
    """A nurse loads the draft into the console: status ``consumed``, audited as ``kiosk_consume``.

    Raises ``QueueError`` 404 for an unknown id and 409 when the draft was already used.
    """
    with _lock:
        rec = get_record(db, draft_id)
        if rec is None or rec.kind != DRAFT_KIND:
            raise QueueError(404, f"no kiosk draft {draft_id}")
        if rec.status != "open":
            raise QueueError(409, f"kiosk draft {rec.payload.get('code')} is already {rec.status}")
        done = update_record(db, draft_id, status="consumed")
    if done is None:
        raise QueueError(404, f"no kiosk draft {draft_id}")
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action="kiosk_consume", actor_role=actor.role, reason=f"{rec.payload.get('code')} loaded",
            config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip
    return _out(done, cfg)


__all__ = [
    "DRAFT_KIND",
    "DraftIn",
    "KioskConfig",
    "KioskDraft",
    "KioskOptions",
    "Receipt",
    "consume_draft",
    "create_draft",
    "kiosk_config",
    "kiosk_faq",
    "kiosk_options",
    "open_drafts",
    "to_draft",
    "unknown_urgent",
    "urgent_picks",
]


class FaqDirection(BaseModel):
    department: str
    room: str
    floor: int
    en: str
    te: str
    hi: str


class FaqItem(BaseModel):
    id: str
    q: Label
    a: Label
    departments: list[FaqDirection] = Field(
        default_factory=list, description="simulated locations (status.yaml)"
    )


class Faq(BaseModel):
    items: list[FaqItem]
    departments_simulated: bool = True


def kiosk_faq(cfg: Settings) -> Faq:
    """F47: ``faq.yaml`` items; the departments item lists ``status.yaml`` directions (simulated)."""
    raw = feature_config(cfg, "faq", {"items": []})
    directions = feature_config(cfg, "status", {"directions": {}}).get("directions", {})
    items = []
    for it in raw.get("items", []):
        deps = (
            [FaqDirection(department=d, **v) for d, v in directions.items()] if it.get("departments") else []
        )
        items.append(FaqItem(id=str(it["id"]), q=Label(**it["q"]), a=Label(**it["a"]), departments=deps))
    return Faq(items=items)
