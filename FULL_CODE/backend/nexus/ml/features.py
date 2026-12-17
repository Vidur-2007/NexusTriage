"""Shared train/serve features from intake, C's analysis and primer Sections 3/7/8 vitals.

Only raw deterministic features are built here. Vocabulary, IDF and scaling are fitted
separately inside each training fold, so validation visits cannot influence them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy import sparse
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import StandardScaler

from nexus.config import Settings, get_settings
from nexus.contracts import CleanVitals, IntakeRecord, RuleFloor, TextAnalysis
from nexus.rules import rule_floor
from nexus.text import analyse
from nexus.vitals import clean_vitals

FloatArray = NDArray[np.float64]


@dataclass
class FeatureFrame:
    """Deterministic feature table and its evidence, in original input order."""

    table: pd.DataFrame
    analyses: list[TextAnalysis]
    vitals: list[CleanVitals]
    floors: list[RuleFloor]

    def take(self, indices: Any) -> FeatureFrame:
        """Select positional rows without changing their order."""
        ids = list(indices)
        return FeatureFrame(
            self.table.iloc[ids].reset_index(drop=True),
            [self.analyses[i] for i in ids],
            [self.vitals[i] for i in ids],
            [self.floors[i] for i in ids],
        )


def _row(rec: IntakeRecord, text: TextAnalysis, vitals: CleanVitals, floor: RuleFloor) -> dict[str, Any]:
    row: dict[str, Any] = {
        "complaint": text.normalised or "__empty__",
        "history": f"{rec.known_conditions or ''} {rec.current_medications or ''}".strip() or "__empty__",
        "age": rec.age,
        "sex": rec.sex,
        "pregnant": rec.pregnant or "blank",
        "arrival_mode": rec.arrival_mode,
        "hour": rec.arrival_ts.hour,
        "weekday": rec.arrival_ts.weekday(),
        "is_sunday_session": int(rec.arrival_ts.weekday() == 6),
        "language": text.language,
        "complaint_category": text.complaint_category or "unknown",
        "fever_days": np.nan if text.fever_days is None else text.fever_days,
        "resource_estimate": np.nan if text.resource_estimate is None else text.resource_estimate,
        "negation_count": len(text.negated),
        "flag_count": len(text.flags),
        "candidate_count": len(text.candidate_flags),
        "level1_signs_count": len(text.level1_signs),
        "usable_count": vitals.usable_count,
        "max_allowed_level": floor.max_allowed_level,
        "danger_hits": sum(h.max_level <= 2 for h in floor.hits),
        "amber_hits": sum(h.max_level == 3 for h in floor.hits),
    }
    row.update(
        {f"context_{k}": int(v) if isinstance(v, bool) else v for k, v in text.context.model_dump().items()}
    )
    for name, reading in vitals.readings.items():
        row[name] = reading.value if reading.state in ("ok", "recovered") else np.nan
        row[f"{name}_state"] = reading.state
    for prefix, hits in (("flag", text.flags), ("candidate", text.candidate_flags)):
        for hit in hits:
            row[f"{prefix}_{hit.code}"] = 1
    return row


def build_features(
    df: pd.DataFrame,
    analyses: list[TextAnalysis] | None = None,
    vitals: list[CleanVitals] | None = None,
    *,
    cfg: Settings | None = None,
    records: list[IntakeRecord] | None = None,
    floors: list[RuleFloor] | None = None,
) -> FeatureFrame:
    """Build row-order-preserving features; accepts precomputed evidence for live requests."""
    from nexus.pipeline import records_from_frame

    settings = cfg or get_settings()
    recs = records if records is not None else records_from_frame(df)
    texts = analyses if analyses is not None else [analyse(r, settings) for r in recs]
    cleaned = vitals if vitals is not None else [clean_vitals(r, settings) for r in recs]
    limits = (
        floors
        if floors is not None
        else [rule_floor(r, v, t, settings) for r, v, t in zip(recs, cleaned, texts, strict=True)]
    )
    rows = [_row(r, t, v, f) for r, t, v, f in zip(recs, texts, cleaned, limits, strict=True)]
    return FeatureFrame(pd.DataFrame(rows), texts, cleaned, limits)


class FeatureEncoder:
    """Fold-local sparse text vocabulary plus scaled, missingness-aware structured features."""

    def __init__(self, options: dict[str, Any]) -> None:
        common = {"sublinear_tf": True, "min_df": int(options.get("min_df", 3)), "dtype": np.float64}
        self.char = TfidfVectorizer(
            analyzer="char",
            ngram_range=(2, 5),
            max_features=int(options.get("char_max_features", 120000)),
            **common,
        )
        self.word = TfidfVectorizer(
            ngram_range=(1, 2), max_features=int(options.get("word_max_features", 40000)), **common
        )
        self.history = TfidfVectorizer(
            ngram_range=(1, 2), max_features=int(options.get("history_max_features", 20000)), **common
        )
        self.structured = DictVectorizer(sparse=True)
        self.scaler = StandardScaler(with_mean=False)
        self.svd_components = int(options.get("svd_components", 0))
        self.svd: Any = None

    @staticmethod
    def _structured(table: pd.DataFrame) -> list[dict[str, Any]]:
        rows = table.drop(columns=["complaint", "history"]).fillna(0).to_dict("records")
        return [{str(key): value for key, value in row.items()} for row in rows]

    def fit(self, frame: FeatureFrame) -> FeatureEncoder:
        """Fit only on the supplied training rows."""
        table = frame.table
        self.char.fit(table["complaint"])
        self.word.fit(table["complaint"])
        self.history.fit(table["history"])
        self.scaler.fit(self.structured.fit_transform(self._structured(table)))
        if self.svd_components:
            matrix = self.char.transform(table["complaint"])
            count = min(self.svd_components, matrix.shape[0] - 1, matrix.shape[1] - 1)
            if count > 0:
                self.svd = TruncatedSVD(n_components=count, n_iter=3, random_state=42).fit(matrix)
        return self

    def dense(self, frame: FeatureFrame, *, text: bool = False) -> FloatArray:
        """Unscaled structured features for EBM; optional text SVD for the XGBoost challenger."""
        values = self.structured.transform(self._structured(frame.table)).toarray()
        if text and self.svd is not None:
            values = np.column_stack(
                [values, self.svd.transform(self.char.transform(frame.table["complaint"]))]
            )
        return np.asarray(values, dtype=float)

    def names(self, *, dense: bool = False, text: bool = False) -> list[str]:
        """Names match each matrix exactly; SVD components are labelled as aggregate text."""
        structured = list(self.structured.get_feature_names_out())
        if dense:
            extra = (
                [f"text_svd_{i}" for i in range(self.svd.n_components)]
                if text and self.svd is not None
                else []
            )
            return structured + extra
        return (
            [f"char:{x}" for x in self.char.get_feature_names_out()]
            + [f"word:{x}" for x in self.word.get_feature_names_out()]
            + [f"history:{x}" for x in self.history.get_feature_names_out()]
            + structured
        )

    def transform(self, frame: FeatureFrame) -> Any:
        """Return CSR features with exactly the fitted vocabulary and column order."""
        table = frame.table
        dense = self.scaler.transform(self.structured.transform(self._structured(table)))
        return sparse.hstack(
            [
                self.char.transform(table["complaint"]),
                self.word.transform(table["complaint"]),
                self.history.transform(table["history"]),
                dense,
            ],
            format="csr",
        )
