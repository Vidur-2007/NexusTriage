"""Nearest synthetic fitting visits, using the fit-only character TF-IDF vocabulary."""

from __future__ import annotations

from nexus.contracts import SimilarCase, TriageResult
from nexus.ml.artifacts import Bundle


def similar_cases(bundle: Bundle, result: TriageResult, count: int = 5) -> list[SimilarCase]:
    if bundle.neighbors is None or not bundle.fit_samples:
        return []
    query = bundle.encoder.char.transform([result.text.normalised or "__empty__"])
    distances, indices = bundle.neighbors.kneighbors(
        query, n_neighbors=min(count + 1, len(bundle.fit_samples))
    )
    cases = []
    for distance, index in zip(distances[0], indices[0], strict=True):
        row = bundle.fit_samples[int(index)]
        if row["visit_id"] == result.visit_id or distance >= 1:
            continue
        cases.append(SimilarCase(**row, similarity=round(float(1 - distance), 6)))
        if len(cases) == count:
            break
    return cases
