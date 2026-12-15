"""Expected-cost decision (Part A spec, ``decide.py``; costs from ``evaluate.py`` via ``costs.yaml``).

Input: the ``RuleFloor``, the model's calibrated probabilities, the ``GateResult`` and settings.
Output: ``Decision``: the level (or ABSTAIN), the expected cost of every allowed option, and a
one-line reason naming the winner and the runner-up.

Order: unassessable -> ABSTAIN; a Level-1 rule -> Level 1; a Level-2 floor -> Level 2; otherwise
the cheapest allowed option under the cost matrix ported from ``evaluate.case_cost``, over the
truth classes E (Level 1/2), 3, 4 and 5. Ties go to the more urgent option.
"""

from __future__ import annotations

from typing import Final, Literal, cast

from nexus.config import CostsConfig, Settings
from nexus.contracts import Decision, GateResult, LevelOrAbstain, ModelOutput, RuleFloor

TruthClass = Literal["E", "3", "4", "5"]
ABSTAIN: Final = "ABSTAIN"
# Most urgent first; ABSTAIN means "send to the nurse now", so it sits between Level 1 and Level 2.
URGENCY_ORDER: tuple[str, ...] = ("1", ABSTAIN, "2", "3", "4", "5")
_TRUTH_LEVEL: dict[TruthClass, int] = {"E": 2, "3": 3, "4": 4, "5": 5}


def case_cost(option: str, truth: TruthClass, costs: CostsConfig) -> float:
    """Port of ``evaluate.case_cost`` for an assessable case. ``option`` is "1".."5" or "ABSTAIN"."""
    emergency = truth == "E"
    if option == ABSTAIN:
        return costs.abstain_ok if emergency else costs.abstain_assessable
    p, t = int(option), _TRUTH_LEVEL[truth]
    if emergency:
        return 0.0 if p <= 2 else costs.missed_emergency
    if p > t:
        return costs.under_per_level * (p - t)
    if p < t:
        return min(costs.over_per_level * (t - p), costs.over_cap)
    return 0.0


def cost_matrix(costs: CostsConfig) -> dict[str, dict[TruthClass, float]]:
    """Full option x truth-class cost table (shown on /api/config)."""
    truths: tuple[TruthClass, ...] = ("E", "3", "4", "5")
    return {opt: {t: case_cost(opt, t, costs) for t in truths} for opt in URGENCY_ORDER}


def truth_probabilities(model: ModelOutput, max_level: int = 5) -> dict[TruthClass, float]:
    """P(E) and P(t) = (1 - P(E)) * P(t | not E) for t in 3/4/5.

    With ``max_level`` < 5 (``policy.condition_on_floor``), non-emergency mass is renormalised over the
    levels the rule floor allows (t <= max_level): a reading that caps the floor at Level 3 says the true
    level is not 4 or 5. Falls back to all three levels when the model puts no mass there.
    """
    p_e = min(max(model.p_emergency, 0.0), 1.0)
    cond = {str(k): max(v, 0.0) for k, v in model.p_level_given_non_emergency.items()}
    keys = [k for k in ("3", "4", "5") if int(k) <= max_level and cond.get(k, 0.0) > 0]
    if not keys:
        keys = ["3", "4", "5"]
    total = sum(cond.get(k, 0.0) for k in keys) or 1.0
    probs: dict[TruthClass, float] = {"E": p_e, "3": 0.0, "4": 0.0, "5": 0.0}
    for k in keys:
        probs[k] = (1 - p_e) * cond.get(k, 0.0) / total  # type: ignore[index]
    return probs


def _expected_costs(
    options: list[str], probs: dict[TruthClass, float], costs: CostsConfig
) -> dict[str, float]:
    return {opt: round(sum(p * case_cost(opt, t, costs) for t, p in probs.items()), 6) for opt in options}


def _allowed_options(floor: RuleFloor, cfg: Settings) -> list[str]:
    if floor.level1_fired:
        return ["1"]
    if floor.max_allowed_level <= 2:
        return ["1", "2"]
    options = ["2", *(str(lvl) for lvl in range(3, floor.max_allowed_level + 1))]
    if floor.max_allowed_level >= cfg.policy.abstain_min_floor:
        options.append(ABSTAIN)
    return options


def _as_level(option: str) -> LevelOrAbstain:
    return ABSTAIN if option == ABSTAIN else cast(LevelOrAbstain, int(option))


def _label(option: str) -> str:
    return option if option == ABSTAIN else f"Level {option}"


def choose(floor: RuleFloor, model: ModelOutput, gate: GateResult, cfg: Settings) -> Decision:
    """Pick the level (or ABSTAIN) with the lowest expected cost that the rule floor allows."""
    if not gate.assessable:
        return Decision(level=ABSTAIN, expected_costs={}, allowed_options=[ABSTAIN], reason=gate.reason)
    options = _allowed_options(floor, cfg)
    cap = floor.max_allowed_level if cfg.policy.condition_on_floor else 5
    costs = _expected_costs(options, truth_probabilities(model, cap), cfg.costs)
    if floor.level1_fired:
        return Decision(level=1, expected_costs=costs, allowed_options=options, reason="Level-1 rule fired")
    if floor.max_allowed_level <= 2:
        reason = "Rule floor allows Level 2 at most; Level 2 chosen"
        return Decision(level=2, expected_costs=costs, allowed_options=options, reason=reason)
    ranked = sorted(options, key=lambda o: (costs[o], URGENCY_ORDER.index(o)))
    best, runner_up = ranked[0], ranked[1]
    reason = f"{_label(best)} cheapest: {costs[best]:.2f} vs {_label(runner_up)} at {costs[runner_up]:.2f}"
    return Decision(level=_as_level(best), expected_costs=costs, allowed_options=options, reason=reason)
