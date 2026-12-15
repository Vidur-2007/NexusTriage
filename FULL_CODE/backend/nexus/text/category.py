"""Complaint category and department hint (Part C spec, step 9; primer Section 5; departments.csv).

``config/text/categories.yaml`` lists categories in priority ``order``; each has routes in the
lexicon-route grammar of ``context_rules``, a ``dept`` and a lock policy. The first category with a
passing route wins; otherwise ``default`` ("medical"). ``specialty_locked`` is true for ``lock: always``
(eye, ENT, dental, skin, injury, surgical: the specialty at any age) and from ``lock_age_min`` years
for the others (OBG, psychiatry, cardiology, chest/TB: below that age a child's complaint goes to
Paediatrics via A's router). Infants below ``unlock_below_age`` (3 months) are never locked and get ``infant_dept``
(Paediatrics) as the hint, since A's router also locks by category name.
"""

from __future__ import annotations

from dataclasses import dataclass

from nexus.config import Settings
from nexus.text.context_rules import Evidence, Route, compile_routes, passes
from nexus.text.lexicon import Vocabulary


@dataclass(frozen=True)
class Category:
    name: str
    dept: str | None
    lock_always: bool
    lock_age_min: float | None
    routes: tuple[Route, ...]


@dataclass(frozen=True)
class Categories:
    ordered: tuple[Category, ...]
    default: Category
    unlock_below_age: float
    infant_dept: str | None


def register(vocab: Vocabulary, cfg: Settings) -> Categories:
    """Compile ``categories.yaml`` (registering its phrases in the vocabulary)."""
    spec = cfg.text.get("categories", {})
    cats = spec.get("categories") or {}

    def make(name: str) -> Category:
        c = cats.get(name) or {}
        age = c.get("lock_age_min")
        return Category(
            name=name,
            dept=c.get("dept"),
            lock_always=c.get("lock") == "always",
            lock_age_min=float(age) if age is not None else None,
            routes=tuple(compile_routes(name, c, vocab, cfg)) if c else (),
        )

    default = spec.get("default", "medical")
    unlock = float(spec.get("unlock_below_age", 0.0))
    ordered = tuple(make(n) for n in spec.get("order") or [])
    return Categories(ordered, make(default), unlock, spec.get("infant_dept"))


def categorise(cats: Categories, ev: Evidence) -> tuple[str, bool, str | None]:
    """(complaint_category, specialty_locked, dept_hint) for one complaint."""
    chosen = next((c for c in cats.ordered if any(passes(r, ev) for r in c.routes)), cats.default)
    if ev.age < cats.unlock_below_age:
        return chosen.name, False, cats.infant_dept
    locked = chosen.lock_always or (chosen.lock_age_min is not None and ev.age >= chosen.lock_age_min)
    return chosen.name, locked, chosen.dept


__all__ = ["Categories", "Category", "categorise", "register"]
