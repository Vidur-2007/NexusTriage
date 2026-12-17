"""Request-local original intake for faithful explanations; no cross-request global patient cache."""

from __future__ import annotations

from contextvars import ContextVar

from nexus.contracts import IntakeRecord, ModelOutput, TriageResult

RECORDS: ContextVar[dict[tuple[str, str, float], IntakeRecord] | None] = ContextVar(
    "nexus_ml_records", default=None
)


def remember(records: list[IntakeRecord], outputs: list[ModelOutput]) -> None:
    """A separate context value is assigned for every inference call, including batch calls."""
    RECORDS.set(
        {(o.manifest_version, r.visit_id, o.p_emergency): r for r, o in zip(records, outputs, strict=True)}
    )


def original(result: TriageResult) -> IntakeRecord | None:
    """Never reconstruct unknown medicines or conditions from a partial result payload."""
    return (RECORDS.get() or {}).get(
        (result.model.manifest_version, result.visit_id, result.model.p_emergency)
    )
