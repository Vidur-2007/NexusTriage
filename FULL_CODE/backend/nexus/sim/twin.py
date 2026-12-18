"""Digital-twin scenario lab over one OPD day (L3 spec F35; catalogue 465).

A ``Scenario`` changes the day the queue model sees: doctors on duty by time (base count, roster blocks,
a break window, an opening shift), arrivals (seeded resampling by a multiplier, a mass-casualty surge),
consult times (a multiplier), an optional nurse triage desk in front of the doctors, aging and the
policy. ``run_scenario`` serves it with the same calling rule as ``queue_model`` (non-preemptive; the
smallest ``(rank, arrival, index)`` is called; aging as in ``sim.yaml``), so the default scenario gives
exactly ``nexus.sim.simulate``'s SimResult (pinned in tests). Everything here is simulated.
"""

from __future__ import annotations

import bisect
import heapq
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field, model_validator

from nexus.config import Settings
from nexus.contracts import SimResult
from nexus.sim import summarise
from nexus.sim.queue_model import QueueConfig, _pick_aged

_MS = 60_000
_INF = 1 << 62
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"


class RosterBlock(BaseModel):
    """``doctors`` on duty from ``start`` to ``end`` instead of the base count."""

    start: str = Field(pattern=HHMM, examples=["09:00"])
    end: str = Field(pattern=HHMM, examples=["11:00"])
    doctors: int = Field(ge=0, le=8)

    @model_validator(mode="after")
    def _order(self) -> RosterBlock:
        if self.end <= self.start:
            raise ValueError("roster block ends before it starts")
        return self


class BreakWindow(BaseModel):
    """``doctors_off`` doctors stop calling patients for ``minutes`` from ``start`` (a consult in progress finishes)."""

    start: str = Field(pattern=HHMM, examples=["11:30"])
    minutes: int = Field(ge=5, le=120)
    doctors_off: int = Field(1, ge=1, le=8)


class Surge(BaseModel):
    """``n`` extra Level 1-2 arrivals from ``at`` (mass casualty), resampled from the day's emergencies."""

    at: str = Field(pattern=HHMM, examples=["10:00"])
    n: int = Field(ge=1, le=80)


class Scenario(BaseModel):
    name: str = Field("", max_length=80)
    date: str = Field("2026-08-25", pattern=r"^\d{4}-\d{2}-\d{2}$")
    policy: Literal["fcfs", "nexus"] = "nexus"
    doctors: int = Field(2, ge=1, le=8, description="base doctors on duty; the brief is 2")
    roster: list[RosterBlock] = Field(default_factory=list, max_length=8)
    break_window: BreakWindow | None = None
    arrival_multiplier: float = Field(1.0, ge=0.5, le=2.0)
    seed: int = Field(7, ge=0, le=1_000_000)
    surge: Surge | None = None
    consult_multiplier: float = Field(1.0, ge=0.5, le=2.0)
    open_shift_min: int = Field(
        0, ge=-60, le=60, description="doctors start this many minutes after opd_start"
    )
    nurses: int = Field(0, ge=0, le=2, description="0 = no triage desk; 1-2 nurses, nurse_minutes each")
    aging: bool | None = Field(None, description="null = sim.yaml aging.enabled")

    def is_brief(self) -> bool:
        """True when nothing but the date, policy and name differs from the brief's day."""
        base = Scenario(date=self.date, policy=self.policy, name=self.name, aging=self.aging)
        return self.model_dump(exclude={"aging"}) == base.model_dump(exclude={"aging"})


class DoctorUse(BaseModel):
    doctor: int
    patients: int
    busy_min: float
    on_duty_min: float
    utilisation: float


class QueuePoint(BaseModel):
    t: str
    waiting_doctor: int
    waiting_nurse: int
    doctors_on_duty: int


class StageWaits(BaseModel):
    nurse_median: float
    nurse_p90: float
    doctor_median: float
    doctor_p90: float
    bottleneck: Literal["nurse desk", "doctors"]


class TwinResult(BaseModel):
    scenario: Scenario
    result: SimResult = Field(description="SimResult for the scenario (timeline omitted)")
    level5_median: float | None
    doctor_hours: float
    utilisation: list[DoctorUse]
    stages: StageWaits
    queue: list[QueuePoint]
    synthetic_patients: int = Field(description="resampled or surge arrivals added to the pack day")
    surge_wait_median: float | None = None
    surge_wait_p90: float | None = None
    last_consult_end: str
    simulated: bool = True


@dataclass(frozen=True)
class Duty:
    """Doctors on duty as a step function of ms after opd_start: ``counts[i]`` holds on ``[bounds[i], bounds[i+1])``."""

    bounds: list[int]
    counts: list[int]

    def on(self, t: int) -> int:
        return self.counts[bisect.bisect_right(self.bounds, t) - 1]

    def next_start(self, d: int, t: int) -> int:
        """Earliest time >= t at which doctor ``d`` (0-based) is on duty; _INF if never again."""
        i = bisect.bisect_right(self.bounds, t) - 1
        while i < len(self.counts):
            if self.counts[i] > d:
                return max(t, self.bounds[i])
            i += 1
        return _INF

    def minutes(self, d: int, end: int) -> float:
        """Doctor ``d``'s on-duty minutes before ``end``."""
        total = 0
        for i, c in enumerate(self.counts):
            lo, hi = self.bounds[i], min(self.bounds[i + 1] if i + 1 < len(self.bounds) else _INF, end)
            if c > d and hi > lo:
                total += hi - lo
        return total / _MS

    @property
    def most(self) -> int:
        return max(self.counts)


def _ms(hhmm: str, opd_start: str) -> int:
    h, m = (int(x) for x in hhmm.split(":"))
    h0, m0 = (int(x) for x in opd_start.split(":"))
    return ((h - h0) * 60 + (m - m0)) * _MS


def duty(s: Scenario, opd_start: str) -> Duty:
    """The scenario's doctors-on-duty step function (the last step is the base count, so someone stays)."""
    shift = s.open_shift_min * _MS
    points = {-_INF, shift}
    for b in s.roster:
        points |= {_ms(b.start, opd_start), _ms(b.end, opd_start)}
    if s.break_window:
        bs = _ms(s.break_window.start, opd_start)
        points |= {bs, bs + s.break_window.minutes * _MS}
    bounds = sorted(points)
    counts = []
    for t in bounds:
        if t < shift:
            counts.append(0)
            continue
        c = s.doctors
        for b in s.roster:  # later blocks win
            if _ms(b.start, opd_start) <= t < _ms(b.end, opd_start):
                c = b.doctors
        if s.break_window:
            bs = _ms(s.break_window.start, opd_start)
            if bs <= t < bs + s.break_window.minutes * _MS:
                c = max(0, c - s.break_window.doctors_off)
        counts.append(c)
    if counts[-1] < 1:
        raise ValueError("no doctor on duty at the end of the day")
    return Duty(bounds, counts)


def arrivals(
    log: pd.DataFrame, levels: dict[str, str], s: Scenario, tcfg: dict[str, Any], emergency: set[str]
) -> tuple[pd.DataFrame, dict[str, str], set[str]]:
    """The day's arrivals under the scenario, its levels, and the surge visit ids (untouched when brief)."""
    if s.arrival_multiplier == 1.0 and s.surge is None and s.consult_multiplier == 1.0:
        return log, levels, set()
    rng = np.random.default_rng(s.seed)
    day = log.copy()
    levels = dict(levels)
    n = len(day)
    t0 = pd.Timestamp(f"{s.date} 08:00")
    close = pd.Timestamp(f"{s.date} {tcfg.get('opd_close', '14:00')}") - pd.Timedelta(seconds=1)
    if s.arrival_multiplier < 1.0:
        keep = np.sort(rng.choice(n, size=max(1, round(n * s.arrival_multiplier)), replace=False))
        day = day.iloc[keep].reset_index(drop=True)
    elif s.arrival_multiplier > 1.0:
        k = round(n * (s.arrival_multiplier - 1.0))
        extra = day.iloc[rng.integers(0, n, size=k)].copy().reset_index(drop=True)
        jitter = rng.uniform(-1, 1, size=k) * float(tcfg.get("jitter_min", 5))
        ts = pd.to_datetime(extra["arrival_ts"]) + pd.to_timedelta(jitter, unit="min")
        extra["arrival_ts"] = (
            ts.where(ts >= t0, t0).where(ts <= close, close).dt.strftime("%Y-%m-%dT%H:%M:%S")
        )
        old = extra["visit_id"].astype(str)
        extra["visit_id"] = [f"{v}~r{j}" for j, v in enumerate(old)]
        levels.update({nv: levels.get(ov, "") for nv, ov in zip(extra["visit_id"], old, strict=True)})
        day = pd.concat([day, extra], ignore_index=True)
    surge_ids: set[str] = set()
    if s.surge is not None:
        pool = log[log["visit_id"].map(levels).isin(emergency)]
        if pool.empty:
            pool = log
        picks = pool.iloc[rng.integers(0, len(pool), size=s.surge.n)].reset_index(drop=True)
        at = pd.Timestamp(f"{s.date} {s.surge.at}")
        offs = np.sort(rng.uniform(0, float(tcfg.get("surge_spread_min", 10)), size=s.surge.n))
        surge = pd.DataFrame(
            {
                "visit_id": [f"SURGE-{j + 1:03d}" for j in range(s.surge.n)],
                "opd_date": s.date,
                "arrival_ts": [
                    (at + pd.Timedelta(minutes=float(o))).strftime("%Y-%m-%dT%H:%M:%S") for o in offs
                ],
                "consult_minutes": picks["consult_minutes"].to_numpy(),
            }
        )
        for vid, src in zip(surge["visit_id"], picks["visit_id"], strict=True):
            lv = levels.get(str(src), "")
            levels[vid] = lv if lv in emergency else "2"
        surge_ids = set(surge["visit_id"])
        day = pd.concat([day, surge], ignore_index=True)
    if s.consult_multiplier != 1.0:
        day["consult_minutes"] = (day["consult_minutes"].astype(float) * s.consult_multiplier).round(2)
    day = day.sort_values(["arrival_ts", "visit_id"], kind="stable").reset_index(drop=True)
    day["token_no"] = np.arange(1, len(day) + 1)
    return day, levels, surge_ids


def _nurse_desk(arr: list[int], nurses: int, nurse_ms: int) -> tuple[list[int], list[int]]:
    """FCFS triage desk: (desk start, ready for the doctor) per patient, in arrival order."""
    if nurses == 0:
        return list(arr), list(arr)
    free = [0] * nurses
    starts, ready = [], []
    for a in arr:
        f = heapq.heappop(free)
        st = max(a, f)
        heapq.heappush(free, st + nurse_ms)
        starts.append(st)
        ready.append(st + nurse_ms)
    return starts, ready


def _serve(
    arr: list[int],
    ready: list[int],
    dur: list[int],
    rank: list[int],
    dt: Duty,
    qcfg: QueueConfig,
    aging: bool,
) -> tuple[list[int], list[int]]:
    """Doctor start time and doctor index per patient (``queue_model._serve_day`` with a duty roster)."""
    n = len(arr)
    starts, who = [0] * n, [0] * n
    free = [(dt.next_start(d, -_INF + 1), d) for d in range(dt.most)]
    heapq.heapify(free)
    waiting: list[tuple[int, int, int]] = []
    nxt = done = 0
    while done < n:
        t, d = heapq.heappop(free)
        if t >= _INF:
            raise ValueError("patients left with no doctor on duty")
        if nxt < n and not waiting and ready[nxt] > t:
            heapq.heappush(free, (dt.next_start(d, ready[nxt]), d))
            continue
        while nxt < n and ready[nxt] <= t:
            heapq.heappush(waiting, (rank[nxt], arr[nxt], nxt))
            nxt += 1
        i = _pick_aged(waiting, t, qcfg) if aging else heapq.heappop(waiting)[2]
        starts[i], who[i] = t, d
        done += 1
        heapq.heappush(free, (dt.next_start(d, t + dur[i]), d))
    return starts, who


def _q(values: pd.Series | np.ndarray, q: float) -> float:
    s = pd.Series(values, dtype=float)
    return round(float(s.quantile(q)), 2) if len(s) else 0.0


def run_scenario(
    log: pd.DataFrame, levels: dict[str, str], s: Scenario, cfg: Settings, tcfg: dict[str, Any]
) -> tuple[TwinResult, SimResult]:
    """Serve the scenario's day; return the twin outputs and the full SimResult (timeline included)."""
    emergency = {str(x) for x in cfg.sim.get("emergency_levels", ["1", "2"])}
    qcfg = QueueConfig.from_sim(cfg.sim, aging=s.aging)
    day, lv, surge_ids = arrivals(log, levels, s, tcfg, emergency)
    dt = duty(s, qcfg.opd_start)

    frame = day.copy()
    frame["arrival"] = pd.to_datetime(frame["arrival_ts"])
    frame["day_start"] = pd.to_datetime(frame["opd_date"].astype(str) + " " + qcfg.opd_start)
    frame["level"] = frame["visit_id"].map(lv).fillna("").astype(str)
    frame["rank"] = frame["level"].map(qcfg.priority_rank).fillna(qcfg.missing_level_rank).astype(int)
    frame = frame.sort_values(["opd_date", "arrival", "token_no"], kind="stable").reset_index(drop=True)
    arr = ((frame["arrival"] - frame["day_start"]).dt.total_seconds() * 1000).round().astype("int64").tolist()
    dur = (frame["consult_minutes"].astype(float) * _MS).round().astype("int64").tolist()
    rank = frame["rank"].astype("int64").tolist() if s.policy == "nexus" else [0] * len(frame)
    nurse_ms = round(float(tcfg.get("nurse_minutes", 0.5)) * _MS)
    desk, ready = _nurse_desk(arr, s.nurses, nurse_ms)
    starts, who = _serve(arr, ready, dur, rank, dt, qcfg, aging=qcfg.aging and s.policy == "nexus")

    start_ms = np.asarray(starts, dtype="int64")
    frame["start_ts"] = frame["day_start"] + pd.to_timedelta(start_ms, unit="ms")
    frame["wait_min"] = (start_ms - np.asarray(arr, dtype="int64")) / _MS
    frame["end_ts"] = frame["start_ts"] + pd.to_timedelta(np.asarray(dur, dtype="int64"), unit="ms")
    full = summarise(
        frame,
        frame["level"].isin(emergency),
        s.policy,
        cfg.model_copy(update={"sim": {**cfg.sim, "policy": s.policy}}),
    )

    end_ms = max((st + du for st, du in zip(starts, dur, strict=True)), default=0)
    first = min((dt.next_start(d, -_INF + 1) for d in range(dt.most)), default=0)
    use = []
    for d in range(dt.most):
        mine = [du for du, w in zip(dur, who, strict=True) if w == d]
        on = dt.minutes(d, end_ms)
        busy = sum(mine) / _MS
        use.append(DoctorUse(doctor=d + 1, patients=len(mine), busy_min=round(busy, 1), on_duty_min=round(on, 1),
                             utilisation=round(busy / on, 3) if on > 0 else 0.0))  # fmt: skip
    nurse_wait = (np.asarray(desk) - np.asarray(arr)) / _MS
    doctor_wait = (start_ms - np.asarray(ready)) / _MS
    stages = StageWaits(
        nurse_median=_q(nurse_wait, 0.5), nurse_p90=_q(nurse_wait, 0.9),
        doctor_median=_q(doctor_wait, 0.5), doctor_p90=_q(doctor_wait, 0.9),
        bottleneck="nurse desk" if s.nurses and _q(nurse_wait, 0.9) > _q(doctor_wait, 0.9) else "doctors",
    )  # fmt: skip
    step = int(tcfg.get("queue_step_min", 15)) * _MS
    arr_a, desk_a, ready_a = np.asarray(arr), np.asarray(desk), np.asarray(ready)
    base = pd.Timestamp(f"{s.date} {qcfg.opd_start}")
    queue = [
        QueuePoint(
            t=(base + pd.Timedelta(milliseconds=t)).strftime("%H:%M"),
            waiting_doctor=int(((ready_a <= t) & (start_ms > t)).sum()),
            waiting_nurse=int(((arr_a <= t) & (desk_a > t)).sum()),
            doctors_on_duty=dt.on(t),
        )
        for t in range(min(0, first), end_ms + step, step)
    ]
    surge_mask = frame["visit_id"].isin(surge_ids)
    l5 = frame.loc[frame["level"] == "5", "wait_min"]
    twin = TwinResult(
        scenario=s,
        result=full.model_copy(update={"timeline_sample": []}),
        level5_median=round(float(l5.median()), 2) if len(l5) else None,
        doctor_hours=round(sum(u.on_duty_min for u in use) / 60, 2),
        utilisation=use,
        stages=stages,
        queue=queue,
        synthetic_patients=int((~frame["visit_id"].isin(set(log["visit_id"]))).sum()),
        surge_wait_median=_q(frame.loc[surge_mask, "wait_min"], 0.5) if surge_ids else None,
        surge_wait_p90=_q(frame.loc[surge_mask, "wait_min"], 0.9) if surge_ids else None,
        last_consult_end=(base + pd.Timedelta(milliseconds=end_ms)).strftime("%H:%M"),
    )
    return twin, full


class Candidate(BaseModel):
    label: str
    doctors: int
    roster: list[RosterBlock]
    doctor_hours: float
    emergency_p90: float
    all_p90: float
    meets: bool


def optimise(
    log: pd.DataFrame,
    levels: dict[str, str],
    s: Scenario,
    cfg: Settings,
    tcfg: dict[str, Any],
    all_p90_max: float,
) -> tuple[list[Candidate], Candidate | None]:
    """Grid search: base doctors x (no extra, or extra doctors in a window); fewest doctor-hours meeting both targets."""
    ocfg = tcfg.get("optimise") or {}
    em_max = float(ocfg.get("emergency_p90_max", 15))
    grid: list[tuple[int, list[RosterBlock], str]] = []
    for b in ocfg.get("base_doctors", [1, 2, 3, 4]):
        grid.append((int(b), [], f"{b} all day"))
        for e in ocfg.get("extra_doctors", [1, 2]):
            for w in ocfg.get("extra_windows", []):
                block = RosterBlock(start=w[0], end=w[1], doctors=int(b) + int(e))
                grid.append((int(b), [block], f"{b} all day, {int(b) + int(e)} {w[0]}-{w[1]}"))
    out = []
    for doctors, roster, label in grid:
        trial = s.model_copy(update={"doctors": doctors, "roster": roster})
        twin, _ = run_scenario(log, levels, trial, cfg, tcfg)
        r = twin.result
        out.append(Candidate(
            label=label, doctors=doctors, roster=roster, doctor_hours=twin.doctor_hours,
            emergency_p90=r.emergency_wait_p90_min, all_p90=r.all_wait_p90_min,
            meets=r.emergency_wait_p90_min <= em_max and r.all_wait_p90_min <= all_p90_max,
        ))  # fmt: skip
    ok = [c for c in out if c.meets]
    best = min(ok, key=lambda c: (c.doctor_hours, c.all_p90)) if ok else None
    return out, best


__all__ = [
    "BreakWindow",
    "Candidate",
    "RosterBlock",
    "Scenario",
    "Surge",
    "TwinResult",
    "duty",
    "optimise",
    "run_scenario",
]
