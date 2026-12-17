"""Nearest synthetic fitting visits, using the fit-only character TF-IDF vocabulary."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np
from sklearn.preprocessing import normalize

from nexus.contracts import SimilarCase, TriageResult
from nexus.ml.artifacts import Bundle


@lru_cache(maxsize=2)
def _unit_rows(neighbors: Any) -> Any:
    """Row-normalised fit matrix, built once per loaded bundle instead of on every request."""
    return normalize(neighbors._fit_X).T.tocsr()  # the fitted brute-force index


def similar_cases(bundle: Bundle, result: TriageResult, count: int = 5) -> list[SimilarCase]:
    """Cosine nearest neighbours (same metric as the fitted brute index), most similar first."""
    if bundle.neighbors is None or not bundle.fit_samples:
        return []
    query = normalize(bundle.encoder.char.transform([result.text.normalised or "__empty__"]))
    similarity = np.asarray((query @ _unit_rows(bundle.neighbors)).toarray()).ravel()
    distances = np.clip(1 - similarity, 0, 2)
    wanted = min(count + 1, len(bundle.fit_samples))
    order = np.argsort(distances, kind="stable")[:wanted]
    cases = []
    for index in order:
        distance = float(distances[index])
        row = bundle.fit_samples[int(index)]
        if row["visit_id"] == result.visit_id or distance >= 1:
            continue
        cases.append(SimilarCase(**row, similarity=round(1 - distance, 6)))
        if len(cases) == count:
            break
    return cases
