"""Staff tasks and visit notes (F33).

- Tasks: ``feature_records(kind=task)`` ``{type: recheck|bring_report|escort|other, to_role, due_min,
  note}``, open until done. Due times are wall-clock (staff work in real time, also during a replay);
  ``overdue`` once past due, ``due_soon`` within ``due_soon_min``. Created and done are audited. The
  doctor's "Request re-check" creates a ``recheck`` task for nurses; a nurse's re-check triage closes it.
- Visit notes: a short message thread per visit (``kind=visit_note``), audited with the length only.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from nexus.audit import append_entry
from nexus.config import Settings
from nexus.db import Database
from nexus.db.models import QueueItemRow
from nexus.db.queue import Actor, QueueError
from nexus.db.records import FeatureRecord, add_record, get_record, list_records, update_record
from nexus.features.l2._config import feature_config

TASK_KIND = "task"
NOTE_KIND = "visit_note"
TaskType = Literal["recheck", "bring_report", "escort", "other"]
StaffRole = Literal["nurse", "doctor"]


class TasksConfig(BaseModel):
    enabled: bool = True
    due_min: dict[str, float] = Field(
        default_factory=lambda: {"recheck": 15.0, "bring_report": 30.0, "escort": 10.0, "other": 30.0}
    )
    due_soon_min: float = 5
    note_max_chars: int = 500
    close_recheck_on_triage: bool = True


class TaskIn(BaseModel):
    visit_id: str
    type: TaskType
    to_role: StaffRole
    due_min: float | None = Field(
        default=None, ge=0, le=24 * 60, description="default from tasks.yaml per type"
    )
    note: str = Field(default="", max_length=300)
    role: StaffRole | None = Field(default=None, description="who asks; from the session when signed in")


class Task(BaseModel):
    id: int
    visit_id: str
    type: str
    to_role: str
    from_role: str
    note: str
    status: str = Field(description="open | done")
    created_at: datetime
    due_at: datetime
    done_at: datetime | None
    done_by: str = ""
    overdue: bool
    due_soon: bool
    minutes_left: float = Field(description="negative when overdue")


class NoteIn(BaseModel):
    text: str = Field(min_length=1)
    role: StaffRole | None = None


class VisitNote(BaseModel):
    id: int
    visit_id: str
    role: str
    text: str
    created_at: datetime


def tasks_config(cfg: Settings) -> TasksConfig:
    """``config/features/tasks.yaml``."""
    return TasksConfig.model_validate(feature_config(cfg, "tasks", {}))


def _audit(db: Database, actor: Actor, action: str, visit_id: str, reason: str) -> None:
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action=action, actor_role=actor.role, visit_id=visit_id, reason=reason,
            config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip


def _check_visit(db: Database, visit_id: str) -> None:
    with db.sessions() as s:
        if s.get(QueueItemRow, visit_id) is None:
            raise QueueError(404, f"{visit_id} is not in the queue")


def task_view(rec: FeatureRecord, cfg: Settings, now: datetime) -> Task:
    """A stored task with its due state at ``now`` (wall clock)."""
    p = rec.payload
    due = datetime.fromisoformat(str(p["due_at"]))
    left = (due - now).total_seconds() / 60
    open_ = rec.status == "open"
    done_at = p.get("done_at")
    return Task(
        id=rec.id, visit_id=rec.visit_id, type=str(p["type"]), to_role=str(p["to_role"]),
        from_role=str(p.get("from_role", "")), note=str(p.get("note", "")), status=rec.status,
        created_at=rec.created_at, due_at=due, done_at=datetime.fromisoformat(str(done_at)) if done_at else None,
        done_by=str(p.get("done_by", "")), overdue=open_ and left < 0,
        due_soon=open_ and 0 <= left <= tasks_config(cfg).due_soon_min, minutes_left=round(left, 1),
    )  # fmt: skip


def create_task(db: Database, body: TaskIn, actor: Actor, cfg: Settings, now: datetime) -> Task:
    """Store an open task, due ``due_min`` from now (audited ``task_created``). 404 unknown visit."""
    _check_visit(db, body.visit_id)
    tc = tasks_config(cfg)
    minutes = body.due_min if body.due_min is not None else tc.due_min.get(body.type, 30)
    payload = {
        "type": body.type, "to_role": body.to_role, "from_role": actor.role, "note": body.note.strip(),
        "due_min": minutes, "due_at": (now + timedelta(minutes=minutes)).isoformat(),
    }  # fmt: skip
    rec = add_record(db, TASK_KIND, payload, visit_id=body.visit_id, status="open")
    _audit(
        db, actor, "task_created", body.visit_id, f"{body.type} for {body.to_role}, due in {minutes:g} min"
    )
    return task_view(rec, cfg, now)


def complete_task(
    db: Database, task_id: int, actor: Actor, cfg: Settings, now: datetime, how: str = ""
) -> Task:
    """Mark a task done (audited ``task_done``). 404 unknown id; 409 already done."""
    rec = get_record(db, task_id)
    if rec is None or rec.kind != TASK_KIND:
        raise QueueError(404, f"no task {task_id}")
    if rec.status != "open":
        raise QueueError(409, f"task {task_id} is already {rec.status}")
    done = update_record(
        db, task_id, status="done", payload={**rec.payload, "done_at": now.isoformat(), "done_by": actor.role}
    )
    if done is None:
        raise QueueError(404, f"no task {task_id}")
    _audit(db, actor, "task_done", rec.visit_id, f"{rec.payload['type']} task #{task_id} done{how}")
    return task_view(done, cfg, now)


def list_tasks(
    db: Database,
    cfg: Settings,
    now: datetime,
    role: str | None = None,
    open_only: bool = True,
    visit_id: str | None = None,
) -> list[Task]:
    """Tasks for a role (or all), overdue first, then by due time."""
    recs = list_records(db, TASK_KIND, visit_id=visit_id, status="open" if open_only else None)
    tasks = [task_view(r, cfg, now) for r in recs if role is None or r.payload.get("to_role") == role]
    return sorted(tasks, key=lambda t: (t.status != "open", t.due_at))


def close_rechecks(db: Database, visit_id: str, actor: Actor, cfg: Settings, now: datetime) -> list[Task]:
    """Close the visit's open re-check tasks after a re-check triage (when ``close_recheck_on_triage``)."""
    if not tasks_config(cfg).close_recheck_on_triage:
        return []
    open_ = [
        r
        for r in list_records(db, TASK_KIND, visit_id=visit_id, status="open")
        if r.payload.get("type") == "recheck"
    ]
    return [complete_task(db, r.id, actor, cfg, now, " by the re-check triage") for r in open_]


def add_note(db: Database, visit_id: str, text: str, actor: Actor, cfg: Settings) -> VisitNote:
    """Add a visit note (audited ``visit_note`` with the length only). 404 unknown visit; 422 empty or long."""
    text = text.strip()
    limit = tasks_config(cfg).note_max_chars
    if not text:
        raise QueueError(422, "the note is empty")
    if len(text) > limit:
        raise QueueError(422, f"the note is {len(text)} characters; the limit is {limit}")
    _check_visit(db, visit_id)
    rec = add_record(db, NOTE_KIND, {"text": text, "role": actor.role}, visit_id=visit_id)
    _audit(db, actor, "visit_note", visit_id, f"visit note added, {len(text)} chars")
    return VisitNote(id=rec.id, visit_id=visit_id, role=actor.role, text=text, created_at=rec.created_at)


def notes_for(db: Database, visit_id: str) -> list[VisitNote]:
    """The visit's notes, oldest first."""
    return [
        VisitNote(id=r.id, visit_id=visit_id, role=str(r.payload.get("role", "")), text=str(r.payload.get("text", "")),
                  created_at=r.created_at)
        for r in list_records(db, NOTE_KIND, visit_id=visit_id)
    ]  # fmt: skip


__all__ = [
    "NOTE_KIND",
    "TASK_KIND",
    "NoteIn",
    "Task",
    "TaskIn",
    "TasksConfig",
    "VisitNote",
    "add_note",
    "close_rechecks",
    "complete_task",
    "create_task",
    "list_tasks",
    "notes_for",
    "task_view",
    "tasks_config",
]
