"""Phrase mining for the red-flag lexicon (Part C spec, "Mine intake_train.csv + train_labels.csv").

FIT PERIOD ONLY: rows dated inside ``paths.yaml: splits.train`` (3–22 Aug). The holdout week (23–29 Aug)
is how we measure and is never read here; ``fit_rows`` refuses any frame that reaches into it.

``mine(code, cfg)`` returns, for one RF_ code, the fit-period complaints that carry it and their
distinctive n-grams (1–3 tokens of the normalised complaint): how many positive and negative
complaints contain each, and the precision it would have alone. ``--misses`` lists positives the
current ``analyse`` does not flag, and ``--false`` lists complaints it flags wrongly (next lexicon pass).

    python -m nexus.text.mine RF_DENGUE_WARNING [--top 40] [--examples 25] [--misses] [--false]
"""

from __future__ import annotations

import argparse
import logging
import math
import sys
from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

from nexus.config import Settings, get_settings
from nexus.pipeline import read_intake_csv
from nexus.text.normalise import normalise

log = logging.getLogger(__name__)


@dataclass
class NGram:
    ngram: str
    pos: int
    neg: int
    precision: float
    score: float


@dataclass
class MiningReport:
    code: str
    n_fit: int
    n_positive: int
    ngrams: list[NGram] = field(default_factory=list)
    positives: list[str] = field(default_factory=list)


def fit_rows(cfg: Settings) -> pd.DataFrame:
    """Fit-period intake rows joined with their labels (never the holdout week)."""
    intake = read_intake_csv(cfg.data_path("intake_train"))
    labels = pd.read_csv(cfg.data_path("train_labels"), dtype=str, keep_default_na=False)
    fit = cfg.paths.splits["train"]
    holdout = cfg.paths.splits["holdout"]
    day = pd.to_datetime(intake["arrival_ts"]).dt.date
    rows = intake.loc[(day >= fit.start) & (day <= fit.end)]
    rows = rows.merge(labels[["visit_id", "red_flags", "triage_level", "department"]], on="visit_id")
    last = pd.to_datetime(rows["arrival_ts"]).dt.date.max()
    if last >= holdout.start:  # defensive: the split config must never let the holdout in
        raise RuntimeError(f"mining frame reaches into the holdout ({last})")
    return rows.reset_index(drop=True)


def _ngrams(tokens: list[str], n_max: int) -> set[str]:
    return {" ".join(tokens[i : i + n]) for n in range(1, n_max + 1) for i in range(len(tokens) - n + 1)}


def mine(
    code: str, cfg: Settings, rows: pd.DataFrame | None = None, n_max: int = 3, top: int = 40
) -> MiningReport:
    """Distinctive n-grams of the fit-period complaints labelled with ``code``."""
    rows = fit_rows(cfg) if rows is None else rows
    norm = [normalise(str(c), cfg) for c in rows["chief_complaint"]]
    is_pos = rows["red_flags"].str.split(";").apply(lambda codes: code in codes).to_list()
    pos_counts: Counter[str] = Counter()
    neg_counts: Counter[str] = Counter()
    for text, pos in zip(norm, is_pos, strict=True):
        (pos_counts if pos else neg_counts).update(_ngrams(text.split(), n_max))
    n_pos = sum(is_pos)
    n_neg = len(rows) - n_pos
    grams = []
    for gram, p in pos_counts.items():
        if p < 2:
            continue
        q = neg_counts.get(gram, 0)
        precision = p / (p + q)
        # Log-odds of the n-gram in positives vs negatives, weighted by its coverage of the positives.
        lift = math.log(((p + 0.5) / (n_pos + 1)) / ((q + 0.5) / (n_neg + 1)))
        grams.append(NGram(gram, p, q, round(precision, 3), round(lift * p / max(n_pos, 1), 4)))
    grams.sort(key=lambda g: (-g.score, -g.pos, g.ngram))
    positives = [str(c) for c, pos in zip(rows["chief_complaint"], is_pos, strict=True) if pos]
    return MiningReport(code, len(rows), n_pos, grams[:top], positives)


def errors(code: str, cfg: Settings, rows: pd.DataFrame | None = None) -> tuple[list[str], list[str]]:
    """Fit-period (missed positives, false positives) of the current ``analyse`` for ``code``."""
    from nexus.pipeline import records_from_frame
    from nexus.text import analyse

    rows = fit_rows(cfg) if rows is None else rows
    misses, false = [], []
    for rec, flags in zip(records_from_frame(rows), rows["red_flags"], strict=True):
        truth = code in flags.split(";")
        got = code in {f.code for f in analyse(rec, cfg).flags}
        line = f"{rec.age:g}{rec.sex} preg={rec.pregnant} | {rec.chief_complaint} | {rec.known_conditions} | {rec.current_medications}"
        if truth and not got:
            misses.append(line)
        elif got and not truth:
            false.append(line)
    return misses, false


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m nexus.text.mine", description=__doc__.split("\n")[0])
    parser.add_argument("code")
    parser.add_argument("--top", type=int, default=40)
    parser.add_argument("--examples", type=int, default=25)
    parser.add_argument("--misses", action="store_true", help="positives the current analyse misses")
    parser.add_argument("--false", action="store_true", help="complaints the current analyse flags wrongly")
    args = parser.parse_args(argv)
    cfg = get_settings()
    rows = fit_rows(cfg)
    out = sys.stdout
    if args.misses or args.false:
        misses, false = errors(args.code, cfg, rows)
        for title, lines, wanted in (("MISSED", misses, args.misses), ("FALSE", false, args.false)):
            if wanted:
                out.write(f"== {title} {args.code}: {len(lines)}\n")
                out.writelines(f"  {line}\n" for line in lines[: args.examples])
        return 0
    report = mine(args.code, cfg, rows, top=args.top)
    out.write(f"== {report.code}: {report.n_positive} of {report.n_fit} fit-period rows\n")
    for g in report.ngrams:
        out.write(f"  {g.score:7.3f}  pos {g.pos:3d}  neg {g.neg:5d}  prec {g.precision:.2f}  {g.ngram}\n")
    out.write("-- complaints\n")
    out.writelines(f"  {c}\n" for c in report.positives[: args.examples])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
