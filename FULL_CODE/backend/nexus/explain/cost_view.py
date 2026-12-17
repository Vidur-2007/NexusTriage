"""Exact costs already computed by Part A; no alternative decision policy."""

from __future__ import annotations

from nexus.contracts import Decision


def cost_view(decision: Decision) -> list[dict[str, str | float | bool]]:
    return [
        {"option": option, "expected_cost": cost, "chosen": option == str(decision.level)}
        for option, cost in decision.expected_costs.items()
    ]
