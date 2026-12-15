"""Validated label joins and the agreed date split (master spec Section 3)."""

from __future__ import annotations

import pandas as pd

from nexus.config import Settings


def load_split(cfg: Settings, *, final: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Join labels one-to-one by visit ID; never include hidden test visits in fitting."""
    from nexus.pipeline import read_intake_csv

    intake = read_intake_csv(cfg.data_path("intake_train"))
    labels = pd.read_csv(cfg.data_path("train_labels"), keep_default_na=False)
    if intake["visit_id"].duplicated().any() or labels["visit_id"].duplicated().any():
        raise ValueError("Training intake and labels must each have unique visit_id values")
    joined = intake.merge(labels, on="visit_id", how="outer", validate="one_to_one", indicator=True)
    if not joined["_merge"].eq("both").all():
        raise ValueError("Every intake visit must have exactly one label, and vice versa")
    joined = joined.drop(columns="_merge")
    day = pd.to_datetime(joined["arrival_ts"]).dt.date
    fit, holdout = cfg.paths.splits["train"], cfg.paths.splits["holdout"]
    train_mask = day.between(fit.start, holdout.end if final else fit.end)
    valid_mask = day.between(holdout.start, holdout.end) if not final else pd.Series(False, index=day.index)
    train, valid = (
        joined.loc[train_mask].reset_index(drop=True),
        joined.loc[valid_mask].reset_index(drop=True),
    )
    if train.empty or (not final and valid.empty):
        raise ValueError("Configured date split has no training or holdout rows")
    return train, valid
