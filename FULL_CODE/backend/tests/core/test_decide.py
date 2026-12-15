"""Expected-cost decision: hand-computed cases and Hypothesis invariants (owner A).

Invariants (Part A spec): the chosen numeric level is never less urgent than the rule floor; raising
P(emergency) never makes the choice less urgent; both still hold when costs.yaml changes (missed
emergency = 30). Also: ABSTAIN only when the floor allows Level 3 or less urgent.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from nexus.config import Settings
from nexus.contracts import GateResult, Level, ModelOutput, RuleFloor
from nexus.decide import URGENCY_ORDER, case_cost, choose, cost_matrix

OK = GateResult(assessable=True, reason="test")
UNASSESSABLE = GateResult(assessable=False, reason="Cannot assess")


def model(p_e: float, p3: float = 0.192, p4: float = 0.470, p5: float = 0.338) -> ModelOutput:
    return ModelOutput(
        p_emergency=p_e,
        p_level_given_non_emergency={"3": p3, "4": p4, "5": p5},
        dept_probs={"General Medicine": 1.0},
        flag_probs={},
        votes=[],
        blend_method="stub",
        manifest_version="test",
    )


def floor(max_level: Level) -> RuleFloor:
    return RuleFloor(max_allowed_level=max_level, hits=[], level1_fired=max_level == 1)


def with_missed(cfg: Settings, missed: float) -> Settings:
    return cfg.model_copy(update={"costs": cfg.costs.model_copy(update={"missed_emergency": missed})})


def urgency(level: object) -> int:
    return URGENCY_ORDER.index(str(level))


# ----------------------------------------------------------------------------- hand-computed cases
def test_cost_matrix_rows(base_settings: Settings) -> None:
    m = cost_matrix(base_settings.costs)
    assert m["4"] == {"E": 20.0, "3": 2.0, "4": 0.0, "5": 1.0}
    assert m["2"] == {"E": 0.0, "3": 1.0, "4": 2.0, "5": 3.0}
    assert m["1"]["5"] == 4.0  # over-triage capped
    assert m["ABSTAIN"] == {"E": 0.0, "3": 1.5, "4": 1.5, "5": 1.5}
    assert case_cost("5", "3", base_settings.costs) == 4.0  # under-triage 2 x 2


@pytest.mark.parametrize(
    ("p_e", "max_level", "expected", "cost"),
    [
        (0.019, 5, 4, 1.08838),  # walk-in prior: 0.38 + 0.981 x (0.192 x 2 + 0.338 x 1)
        (0.16, 5, "ABSTAIN", 1.26),  # brought by family: 1.5 x 0.84
        (0.30, 5, "ABSTAIN", 1.05),  # ambulance
        (0.019, 3, 3, 0.38),  # floor 3: non-emergency mass renormalised onto L3, so L3 costs only 0.019 x 20
        (0.0, 4, 4, 0.58006),  # floor 4: P(3) = 0.192 / 0.662, L4 costs 2 x that
        (0.019, 2, 2, None),  # Level-2 floor returns directly
        (0.019, 1, 1, None),  # Level-1 rule returns directly
    ],
)
def test_hand_computed(
    base_settings: Settings, p_e: float, max_level: Level, expected: object, cost: float | None
) -> None:
    d = choose(floor(max_level), model(p_e), OK, base_settings)
    assert d.level == expected
    if cost is not None:
        assert d.expected_costs[str(expected)] == pytest.approx(cost, abs=1e-4)
        assert "cheapest" in d.reason


def test_unassessable_abstains(base_settings: Settings) -> None:
    d = choose(floor(1), model(0.9), UNASSESSABLE, base_settings)
    assert d.level == "ABSTAIN"
    assert d.allowed_options == ["ABSTAIN"]


def test_level2_floor_never_abstains(base_settings: Settings) -> None:
    d = choose(floor(2), model(0.99), OK, base_settings)
    assert d.level == 2
    assert "ABSTAIN" not in d.allowed_options


def test_missed_cost_change_moves_decision(base_settings: Settings) -> None:
    assert choose(floor(5), model(0.02), OK, base_settings).level == 4  # 1.11 vs ABSTAIN 1.47
    assert (
        choose(floor(5), model(0.02), OK, with_missed(base_settings, 60)).level == "ABSTAIN"
    )  # 1.91 vs 1.47


# ----------------------------------------------------------------------------- Hypothesis invariants
probs = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)
cond = st.tuples(probs, probs, probs).filter(lambda t: sum(t) > 1e-6)
levels = st.sampled_from([1, 2, 3, 4, 5])
missed_costs = st.sampled_from([20.0, 30.0])


@settings(max_examples=300, deadline=None)
@given(p_e=probs, c=cond, max_level=levels, missed=missed_costs)
def test_never_less_urgent_than_floor(
    base_settings: Settings, p_e: float, c: tuple[float, float, float], max_level: Level, missed: float
) -> None:
    d = choose(floor(max_level), model(p_e, *c), OK, with_missed(base_settings, missed))
    if d.level == "ABSTAIN":
        assert max_level >= base_settings.policy.abstain_min_floor
    else:
        assert d.level <= max_level
    assert str(d.level) in d.allowed_options


@settings(max_examples=300, deadline=None)
@given(p_a=probs, p_b=probs, c=cond, max_level=levels, missed=missed_costs)
def test_raising_p_emergency_never_less_urgent(
    base_settings: Settings,
    p_a: float,
    p_b: float,
    c: tuple[float, float, float],
    max_level: Level,
    missed: float,
) -> None:
    cfg = with_missed(base_settings, missed)
    low, high = sorted((p_a, p_b))
    d_low = choose(floor(max_level), model(low, *c), OK, cfg)
    d_high = choose(floor(max_level), model(high, *c), OK, cfg)
    assert urgency(d_high.level) <= urgency(d_low.level)


def test_condition_on_floor_toggle(base_settings: Settings) -> None:
    off = base_settings.model_copy(
        update={"policy": base_settings.policy.model_copy(update={"condition_on_floor": False})}
    )
    assert choose(floor(3), model(0.019), OK, base_settings).level == 3
    assert choose(floor(3), model(0.019), OK, off).level == "ABSTAIN"  # 1.47 vs L3 1.50 on raw priors
    infant = choose(floor(4), model(0.019), OK, base_settings)
    assert infant.level in (3, 4)
    assert "5" not in infant.allowed_options
