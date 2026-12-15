"""Command line: ``python -m nexus <command>`` (Part A spec, ``cli.py``).

``run --split holdout|all-train`` triages the labelled rows, writes ``results/<run_id>/``, scores
them with the unchanged official ``tools/evaluate_official.py``, saves ``score.json`` and appends a
row to ``results/ladder.csv``. ``run --input X --out Y`` writes a submission (validated, not scored).
``baseline`` scores the official baseline on the same split as ladder row 0.
``serve`` runs the API on :8000; ``openapi`` exports docs/api/openapi.json; ``train`` delegates to Part B;
``package`` lands in Phase 3. Each split run also writes ``rule_hits.json`` (rows per rule) for /api/rules.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import subprocess
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from nexus.config import FULL_CODE_DIR, TOOLS_DIR, Settings, get_settings
from nexus.contracts import TriageResult
from nexus.output import validate_submission, write_submission
from nexus.pipeline import read_intake_csv, triage_frame

log = logging.getLogger("nexus")

LADDER_COLUMNS = [
    "run_id", "git_sha", "config_hash", "manifest_version", "split", "primary", "recall",
    "safety", "dept_acc", "flag_f1", "abstain_rate", "notes",
]  # fmt: skip
SPLITS = ("holdout", "all-train")
RULE_HITS_FILE = "rule_hits.json"


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return "nogit"
    return out.stdout.strip()


def _labelled_split(cfg: Settings, split: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Intake rows and labels of a split, joined on visit_id (labels are not in intake order)."""
    intake = read_intake_csv(cfg.data_path("intake_train"))
    labels = pd.read_csv(cfg.data_path("train_labels"), dtype=str, keep_default_na=False)
    if split == "holdout":
        rng = cfg.paths.splits["holdout"]
        day = pd.to_datetime(intake["arrival_ts"]).dt.date
        intake = intake.loc[(day >= rng.start) & (day <= rng.end)].reset_index(drop=True)
    return intake, labels[labels["visit_id"].isin(set(intake["visit_id"]))]


def _score(pred_path: Path, labels: pd.DataFrame, run_dir: Path) -> dict[str, Any]:
    """Run the official scorer as a subprocess, exactly as the organisers do."""
    with tempfile.TemporaryDirectory() as tmp:
        truth = Path(tmp) / "truth.csv"
        labels.to_csv(truth, index=False, encoding="utf-8")
        cmd = [sys.executable, str(TOOLS_DIR / "evaluate_official.py"), "--submission", str(pred_path),
               "--truth", str(truth), "--out", str(run_dir / "score.json")]  # fmt: skip
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=False)
    sys.stdout.write(proc.stdout)
    if proc.returncode != 0:
        raise RuntimeError(f"evaluate_official.py failed ({proc.returncode}): {proc.stderr.strip()}")
    result: dict[str, Any] = json.loads((run_dir / "score.json").read_text(encoding="utf-8"))
    return result


def _append_ladder(cfg: Settings, row: dict[str, Any]) -> None:
    ladder = cfg.resolved_results_dir / "ladder.csv"
    new = not ladder.exists()
    with ladder.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=LADDER_COLUMNS)
        if new:
            writer.writeheader()
        writer.writerow(row)


def _record(cfg: Settings, run_id: str, split: str, score: dict[str, Any], manifest: str, notes: str) -> None:
    n = max(int(score["n_scored"]), 1)
    _append_ladder(cfg, {
        "run_id": run_id, "git_sha": _git_sha(), "config_hash": cfg.config_hash, "manifest_version": manifest,
        "split": split, "primary": score["primary_score"], "recall": score["emergency_recall"],
        "safety": score["normalised_safety_score"], "dept_acc": score["department_accuracy"],
        "flag_f1": score["red_flag_micro_f1"], "abstain_rate": round(score["n_abstain"] / n, 6), "notes": notes,
    })  # fmt: skip


def _new_run_dir(cfg: Settings, tag: str) -> tuple[str, Path]:
    run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{tag}"
    run_dir = cfg.resolved_results_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_id, run_dir


def _write_rule_hits(results: list[TriageResult], run_dir: Path) -> None:
    """Rows each rule fires on (read by GET /api/rules as hits_on_holdout)."""
    counts = Counter(rule_id for r in results for rule_id in {h.rule_id for h in r.rule_floor.hits})
    payload = {"n_rows": len(results), "hits": dict(sorted(counts.items()))}
    (run_dir / RULE_HITS_FILE).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def cmd_run(args: argparse.Namespace) -> int:
    cfg = get_settings()
    if args.input:
        intake_path = Path(args.input)
        out = Path(args.out) if args.out else cfg.submission_path
        results = triage_frame(read_intake_csv(intake_path))
        write_submission(results, out)
        problems = validate_submission(out, intake_path, cfg)
        for p in problems:
            log.error("format: %s", p)
        print(f"Wrote {len(results)} predictions to {out} ({'INVALID' if problems else 'format OK'})")
        return 1 if problems else 0
    intake, labels = _labelled_split(cfg, args.split)
    run_id, run_dir = _new_run_dir(cfg, args.split)
    results = triage_frame(intake)
    pred = write_submission(results, run_dir / "predictions.csv")
    _write_rule_hits(results, run_dir)
    problems = validate_submission(pred, None, cfg)
    if problems:
        for p in problems:
            log.error("format: %s", p)
        return 1
    print(f"{args.split}: {len(results)} visits -> {pred}")
    if args.check_format:
        print("format OK (--check-format: not scored)")
        return 0
    manifest = results[0].versions["models"] if results else "none"
    score = _score(pred, labels, run_dir)
    _record(cfg, run_id, args.split, score, manifest, args.notes or f"stubs: {results[0].versions['stubs']}")
    print(f"Saved {run_dir / 'score.json'}  PRIMARY {score['primary_score']:.4f}")
    return 0


def cmd_baseline(args: argparse.Namespace) -> int:
    cfg = get_settings()
    intake, labels = _labelled_split(cfg, args.split)
    run_id, run_dir = _new_run_dir(cfg, f"{args.split}-baseline")
    pred = run_dir / "predictions.csv"
    with tempfile.TemporaryDirectory() as tmp:
        inp = Path(tmp) / "intake.csv"
        intake.to_csv(inp, index=False, encoding="utf-8")
        cmd = [
            sys.executable,
            str(TOOLS_DIR / "baseline_official.py"),
            "--input",
            str(inp),
            "--out",
            str(pred),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
    score = _score(pred, labels, run_dir)
    _record(cfg, run_id, args.split, score, "baseline", "official baseline (ladder row 0)")
    return 0


def cmd_train(args: argparse.Namespace) -> int:
    try:
        from nexus.ml import train  # type: ignore[attr-defined]  # Part B delivers nexus.ml.train
    except ImportError:
        log.error("nexus.ml.train is not there yet (Part B, branch part-b/ml-xai).")
        return 1
    result: int = train.main(final=args.final)
    return result


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("nexus.api:create_app", factory=True, host=args.host, port=args.port, reload=args.reload)
    return 0


def cmd_openapi(args: argparse.Namespace) -> int:
    from nexus.api import create_app

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    spec = create_app().openapi()
    out.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {out} ({len(spec['paths'])} paths)")
    return 0


def cmd_not_ready(args: argparse.Namespace) -> int:
    log.error("'%s' lands in a later phase of part-a/safety-core.", args.command)
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nexus", description="Nexus Triage command line")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="triage a split (and score it) or an input CSV")
    run.add_argument("--split", choices=SPLITS, default="holdout")
    run.add_argument("--input", help="intake CSV to triage instead of a labelled split")
    run.add_argument("--out", help="output CSV for --input (default: submission/H1_predictions.csv)")
    run.add_argument("--check-format", action="store_true", help="validate the output only, do not score")
    run.add_argument("--notes", default="", help="note for results/ladder.csv")
    run.set_defaults(func=cmd_run)
    base = sub.add_parser("baseline", help="score the official baseline on a split (ladder row 0)")
    base.add_argument("--split", choices=SPLITS, default="holdout")
    base.set_defaults(func=cmd_baseline)
    train = sub.add_parser("train", help="train the model ensemble (Part B)")
    train.add_argument("--final", action="store_true")
    train.set_defaults(func=cmd_train)
    serve = sub.add_parser("serve", help="run the API (uvicorn)")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    serve.set_defaults(func=cmd_serve)
    openapi = sub.add_parser("openapi", help="export the OpenAPI schema")
    openapi.add_argument("--out", default=str(FULL_CODE_DIR / "docs" / "api" / "openapi.json"))
    openapi.set_defaults(func=cmd_openapi)
    sub.add_parser("package", help="later phase").set_defaults(func=cmd_not_ready)
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    code: int = args.func(args)
    return code
