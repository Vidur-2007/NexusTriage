"""Full-pipeline evaluation using public Part A stages and the unchanged official scorer."""

from __future__ import annotations

import importlib.util
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from nexus.config import TOOLS_DIR, Settings
from nexus.contracts import ModelOutput, TriageResult
from nexus.decide import choose
from nexus.departments import route
from nexus.flags import merge
from nexus.gate import check_assessable
from nexus.ml.features import FeatureFrame
from nexus.output import write_submission
from nexus.pipeline import records_from_frame


@lru_cache(maxsize=1)
def official() -> Any:
    spec = importlib.util.spec_from_file_location("nexus_official_scorer", TOOLS_DIR / "evaluate_official.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("Official scorer is missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def outcomes(
    df: pd.DataFrame, frame: FeatureFrame, outputs: list[ModelOutput], cfg: Settings
) -> list[TriageResult]:
    """The same public gate/decision/routing/flag stages as pipeline.triage_frame; no model refit."""
    results = []
    for rec, text, vitals, floor, model in zip(
        records_from_frame(df), frame.analyses, frame.vitals, frame.floors, outputs, strict=True
    ):
        gate = check_assessable(rec, vitals, text, cfg)
        decision = choose(floor, model, gate, cfg)
        results.append(
            TriageResult(
                visit_id=rec.visit_id,
                level=decision.level,
                department=route(rec, text, model, decision.level, cfg),
                red_flags=merge(text, model, vitals, decision.level, cfg),
                confidence=None,
                vitals=vitals,
                gate=gate,
                text=text,
                rule_floor=floor,
                model=model,
                decision=decision,
                explanation=None,
                latency_ms=0,
                versions={
                    "models": model.manifest_version,
                    "config": cfg.config_hash,
                    "pipeline": cfg.policy.pipeline_version,
                },
            )
        )
    return results


def score_results(results: list[TriageResult], truth: pd.DataFrame) -> dict[str, Any]:
    """Run official CSV parsing and scoring, including its format checks."""
    scorer = official()
    with tempfile.TemporaryDirectory(prefix="nexus-score-") as temporary:
        path = Path(temporary)
        write_submission(results, path / "prediction.csv")
        truth.to_csv(path / "truth.csv", index=False)
        value: dict[str, Any] = scorer.score(
            scorer.load_submission(str(path / "prediction.csv")), scorer.load_truth(str(path / "truth.csv"))
        )
    return value


def tune_flags(results: list[TriageResult], truth: pd.DataFrame, cfg: Settings) -> dict[str, float]:
    """Coordinate threshold search maximises micro-F1 of the final merged flags, including abstentions."""
    codes = cfg.rules.red_flag_codes
    known = {row.visit_id: set(str(row.red_flags).split(";")) for row in truth.itertuples()}
    target = np.array([[code in known[r.visit_id] for code in codes] for r in results], dtype=bool)
    fixed = np.array(
        [
            [
                code in merge(r.text, r.model.model_copy(update={"flag_probs": {}}), r.vitals, r.level, cfg)
                for code in codes
            ]
            for r in results
        ],
        dtype=bool,
    )
    allowed = np.array(
        [
            r.level == "ABSTAIN" or int(r.level) < 3 or not cfg.policy.drop_flags_when_level_ge_3
            for r in results
        ]
    )
    probabilities = np.array([[r.model.flag_probs.get(code, -1) for code in codes] for r in results])
    thresholds = {
        code: float(cfg.models.get("flag_thresholds", {}).get(code, cfg.policy.default_flag_threshold))
        for code in codes
    }
    predicted = fixed | ((probabilities >= np.array([thresholds[c] for c in codes])) & allowed[:, None])

    def quality(values: Any) -> float:
        tp = int((values & target).sum())
        fp = int((values & ~target).sum())
        fn = int((~values & target).sum())
        return 2 * tp / max(2 * tp + fp + fn, 1)

    for _ in range(2):
        for col, code in enumerate(codes):
            if probabilities[:, col].max() < 0:
                continue
            winner, best = thresholds[code], quality(predicted)
            predicted[:, col].copy()
            for threshold in np.r_[np.linspace(0.05, 0.95, 19), 1.000001]:
                predicted[:, col] = fixed[:, col] | ((probabilities[:, col] >= threshold) & allowed)
                current = quality(predicted)
                if current > best + 1e-12 or (abs(current - best) < 1e-12 and threshold > winner):
                    best, winner = current, float(threshold)
            thresholds[code] = winner
            predicted[:, col] = fixed[:, col] | ((probabilities[:, col] >= winner) & allowed)
    return thresholds
