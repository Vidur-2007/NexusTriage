"""Queue simulation tests (Part C spec "Tests": FCFS reproduces fcfs_consult_start_ts; priority sanity)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from nexus import sim
from nexus.config import Settings
from nexus.sim.queue_model import QueueConfig, run_queue
from nexus.sim.replay import replay_day


def _log(rows: list[tuple[str, str, float]], day: str = "2026-08-25") -> pd.DataFrame:
    """(visit_id, HH:MM:SS arrival, consult minutes) -> arrival_log frame."""
    return pd.DataFrame(
        {
            "visit_id": [r[0] for r in rows],
            "opd_date": day,
            "token_no": range(1, len(rows) + 1),
            "arrival_ts": [f"{day}T{r[1]}" for r in rows],
            "consult_minutes": [r[2] for r in rows],
        }
    )


def _with(cfg: Settings, **sim: object) -> Settings:
    return cfg.model_copy(update={"sim": {**cfg.sim, **sim}})


def _starts(served: pd.DataFrame) -> dict[str, str]:
    return dict(zip(served["visit_id"], served["start_ts"].dt.strftime("%H:%M:%S"), strict=True))


def test_sim_yaml_defaults(base_settings: Settings) -> None:
    s = base_settings.sim
    assert s["doctors"] == 2
    assert s["opd_start"] == "08:00"
    rank = s["priority_rank"]
    assert rank["1"] < rank["ABSTAIN"] < rank["2"] < rank["3"] < rank["4"] < rank["5"]
    assert s["aging"]["enabled"] is False


def test_fcfs_two_doctors_by_hand() -> None:
    log = _log([("a", "08:00:00", 10), ("b", "08:01:00", 10), ("c", "08:02:00", 1), ("d", "08:30:00", 1)])
    served = run_queue(log, {}, QueueConfig(doctors=2), "fcfs")
    assert _starts(served) == {"a": "08:00:00", "b": "08:01:00", "c": "08:10:00", "d": "08:30:00"}
    assert served.set_index("visit_id")["wait_min"].to_dict() == {"a": 0, "b": 0, "c": 8, "d": 0}


def test_doctors_never_start_before_opd_start() -> None:
    log = _log([("early", "07:50:00", 5)])
    served = run_queue(log, {}, QueueConfig(doctors=2), "fcfs")
    assert _starts(served) == {"early": "08:00:00"}


def test_nexus_is_non_preemptive_priority_fifo_within_level(base_settings: Settings) -> None:
    qcfg = QueueConfig.from_sim(base_settings.sim)
    log = _log(
        [("busy", "08:00:00", 10), ("l5", "08:01:00", 1), ("l3a", "08:02:00", 1), ("l3b", "08:03:00", 1),
         ("abst", "08:04:00", 1), ("l2", "08:05:00", 1), ("l1", "08:09:00", 1)]
    )  # fmt: skip
    levels = {"busy": "5", "l5": "5", "l3a": "3", "l3b": "3", "abst": "ABSTAIN", "l2": "2", "l1": "1"}
    order = run_queue(log, levels, QueueConfig(doctors=1, priority_rank=qcfg.priority_rank), "nexus")
    seq = order.sort_values("start_ts")["visit_id"].tolist()
    # the level-5 patient already being seen is not interrupted; then 1, ABSTAIN, 2, 3 (FIFO), 5
    assert seq == ["busy", "l1", "abst", "l2", "l3a", "l3b", "l5"]


def test_aging_bounds_the_mild_wait_but_never_overtakes_emergencies(base_settings: Settings) -> None:
    rank = QueueConfig.from_sim(base_settings.sim).priority_rank
    # one doctor kept busy by a stream of level-3 patients; a level-5 patient arrives early
    rows = [("first", "08:00:00", 3.0), ("old5", "08:00:30", 1.0)]
    rows += [(f"l3_{i}", f"08:{1 + 2 * i:02d}:00", 3.0) for i in range(25)]
    rows += [("l2_late", "09:00:00", 1.0)]
    levels = {"first": "3", "old5": "5", "l2_late": "2"} | {f"l3_{i}": "3" for i in range(25)}
    log = _log(rows)
    plain = run_queue(log, levels, QueueConfig(doctors=1, priority_rank=rank), "nexus").set_index("visit_id")
    aged = run_queue(
        log, levels, QueueConfig(doctors=1, priority_rank=rank, aging=True, minutes_per_rank=30, floor_rank=3),
        "nexus",
    ).set_index("visit_id")  # fmt: skip
    assert aged.at["old5", "wait_min"] < plain.at["old5", "wait_min"]
    assert aged.at["old5", "wait_min"] <= 60 + 3  # reaches the level-3 lane after 2 x 30 min
    assert aged.at["l2_late", "wait_min"] <= 3  # an emergency still goes first
    assert plain.at["l2_late", "wait_min"] <= 3


def test_simulate_contract_and_policy_switch(base_settings: Settings) -> None:
    log = _log([("a", "08:00:00", 10), ("b", "08:00:10", 10), ("c", "08:00:20", 1), ("d", "08:00:30", 1)])
    levels = {"a": "4", "b": "4", "c": "5", "d": "1"}
    fcfs = sim.simulate(log, levels, _with(base_settings, policy="fcfs", doctors=1))
    nexus = sim.simulate(log, levels, _with(base_settings, policy="nexus", doctors=1))
    assert (fcfs.policy, nexus.policy) == ("fcfs", "nexus")
    assert fcfs.n_patients == nexus.n_patients == 4
    assert nexus.emergency_wait_median_min < fcfs.emergency_wait_median_min
    assert set(nexus.wait_by_level_median_min) == {"1", "4", "5"}
    row = nexus.timeline_sample[0]
    assert set(row) >= {"visit_id", "arrival_min", "start_min", "level"}
    assert [r["visit_id"] for r in nexus.timeline_sample] == ["a", "b", "c", "d"]


def test_missing_levels_are_reported_as_unknown(base_settings: Settings) -> None:
    res = sim.simulate(_log([("a", "08:00:00", 1)]), {}, _with(base_settings, policy="nexus"))
    assert res.wait_by_level_median_min == {"unknown": 0.0}
    assert res.emergency_wait_median_min == 0.0


# ---------------------------------------------------------------------------------------- real pack
@pytest.fixture
def arrival_log(real_data: Path) -> pd.DataFrame:
    return pd.read_csv(real_data / "arrival_log.csv", dtype={"visit_id": str, "opd_date": str})


def test_fcfs_reproduces_organisers_start_times_for_every_visit(
    arrival_log: pd.DataFrame, base_settings: Settings
) -> None:
    served = run_queue(arrival_log, {}, QueueConfig.from_sim(base_settings.sim), "fcfs")
    assert len(served) == len(arrival_log) > 30_000
    got = served.set_index("visit_id")["start_ts"].dt.strftime("%Y-%m-%dT%H:%M:%S")
    want = arrival_log.set_index("visit_id")["fcfs_consult_start_ts"]
    mismatched = (got.reindex(want.index) != want).sum()
    assert mismatched == 0


def test_priority_never_makes_emergencies_wait_longer_on_a_sample_day(
    arrival_log: pd.DataFrame, base_settings: Settings, real_data: Path
) -> None:
    labels = pd.read_csv(real_data / "train_labels.csv", dtype={"visit_id": str})
    levels = dict(zip(labels["visit_id"], labels["triage_level"].astype(str), strict=True))
    day = arrival_log[arrival_log["opd_date"] == "2026-08-10"]
    qcfg = QueueConfig.from_sim(base_settings.sim)
    fcfs = run_queue(day, levels, qcfg, "fcfs").set_index("visit_id")["wait_min"]
    nexus = run_queue(day, levels, qcfg, "nexus").set_index("visit_id")["wait_min"]
    emerg = [v for v in day["visit_id"] if levels.get(v) in {"1", "2"}]
    assert emerg
    worse = [v for v in emerg if nexus[v] > fcfs[v] + 1e-9]
    assert not worse
    assert nexus[emerg].median() < fcfs[emerg].median()


def test_replay_day_yields_records_in_arrival_order(real_data: Path, base_settings: Settings) -> None:
    items = list(replay_day("2026-08-25", base_settings))
    assert len(items) > 500
    minutes = [m for m, _ in items]
    assert minutes == sorted(minutes)
    assert minutes[0] >= 0
    assert all(rec.visit_id.startswith("OPD-") for _, rec in items)
    assert list(replay_day("2026-01-01", base_settings)) == []
