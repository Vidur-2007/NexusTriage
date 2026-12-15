"""Command line: ``python -m nexus <command>`` (Part A spec, ``cli.py``).

``run --split holdout|all-train`` triages the labelled rows, writes ``results/<run_id>/``, scores
them with the unchanged official ``tools/evaluate_official.py``, saves ``score.json`` and appends a
row to ``results/ladder.csv``. ``run --input X --out Y`` writes a submission (validated, not scored).
``baseline`` scores the official baseline on the same split as ladder row 0.
``serve`` runs the API on :8000; ``openapi`` exports docs/api/openapi.json; ``train`` delegates to Part B.
``package --team-id ID`` builds ``ID_H1.zip`` from a fresh clone of HEAD (refuses an invalid submission).
``bench`` measures ``POST /api/triage`` latency over holdout records into ``results/latency.json``.
``ladder`` prints results/ladder.csv as a markdown table (``--update-readme`` refreshes the README's copy).
Each split run also writes ``rule_hits.json`` (rows per rule) for /api/rules.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from nexus.config import FULL_CODE_DIR, TOOLS_DIR, Settings, get_settings
from nexus.contracts import TriageResult
from nexus.output import validate_submission, write_submission
from nexus.pipeline import read_intake_csv, records_from_frame, triage_frame

log = logging.getLogger("nexus")

LADDER_COLUMNS = [
    "run_id", "git_sha", "config_hash", "manifest_version", "split", "primary", "recall",
    "safety", "dept_acc", "flag_f1", "abstain_rate", "notes",
]  # fmt: skip
SPLITS = ("holdout", "all-train")
PACKAGE_TOP_LEVEL = ("README.md", "submission", "FULL_CODE", ".gitignore", "LICENSE")
SUBMISSION_FILE = Path("submission") / "H1_predictions.csv"
NEVER_PACKAGED = ("FULL_CODE/data/", ".env")  # gitignored anyway; double-checked in the zip
TEAM_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
README_LADDER = re.compile(r"(<!-- ladder:start -->\n).*?(<!-- ladder:end -->)", re.DOTALL)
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


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True)
    return out.stdout.strip()


def _zip_tree(clone: Path, out: Path) -> int:
    """Zip the allowed top-level entries of ``clone`` into ``out``; returns the number of files."""
    n = 0
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for top in PACKAGE_TOP_LEVEL:
            root = clone / top
            files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
            for path in files:
                arc = path.relative_to(clone).as_posix()
                if "__pycache__" in arc or arc.startswith(NEVER_PACKAGED):
                    continue
                zf.write(path, arc)
                n += 1
    return n


def _check_zip(out: Path) -> list[str]:
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
    tops = {n.split("/", 1)[0] for n in names}
    problems = [f"unexpected top-level entry: {t}" for t in sorted(tops - set(PACKAGE_TOP_LEVEL))]
    problems += [f"missing top-level entry: {t}" for t in PACKAGE_TOP_LEVEL if t not in tops]
    problems += [f"must not be packaged: {n}" for n in names if n.startswith(NEVER_PACKAGED)]
    return problems


def cmd_package(args: argparse.Namespace) -> int:
    """Build <team>_H1.zip from a fresh clone of HEAD (uncommitted changes are not included)."""
    try:
        return _package(args)
    except (OSError, subprocess.CalledProcessError) as exc:
        detail = exc.stderr.strip() if isinstance(exc, subprocess.CalledProcessError) and exc.stderr else exc
        log.error("package failed: %s", detail)
        return 1


def _package(args: argparse.Namespace) -> int:
    cfg = get_settings()
    if not TEAM_ID.match(args.team_id):
        log.error("team id must be 1-40 letters, digits, '-' or '_': %r", args.team_id)
        return 1
    repo = Path(args.repo).resolve()
    sha = _git(repo, "rev-parse", "HEAD")
    if _git(repo, "status", "--porcelain", "--untracked-files=no"):
        log.warning("uncommitted changes are NOT packaged (fresh clone of %s)", sha[:7])
    intake = cfg.data_path("intake_test")
    if not intake.is_file():
        log.error("refusing: the validator needs %s (copy the data pack into FULL_CODE/data/)", intake)
        return 1
    out = Path(args.out).resolve() if args.out else repo / f"{args.team_id}_H1.zip"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        clone = Path(tmp) / "clone"
        subprocess.run(
            ["git", "clone", "--quiet", "--no-hardlinks", str(repo), str(clone)],
            check=True,
            capture_output=True,
            text=True,
        )
        _git(clone, "checkout", "--quiet", sha)
        missing = [t for t in PACKAGE_TOP_LEVEL if not (clone / t).exists()]
        if missing:
            log.error("refusing: HEAD has no %s", ", ".join(missing))
            return 1
        problems = validate_submission(clone / SUBMISSION_FILE, intake, cfg)
        if problems:
            for p in problems:
                log.error("submission: %s", p)
            log.error("refusing to package: %s fails the validator", SUBMISSION_FILE.as_posix())
            return 1
        left_out = sorted(p.name for p in clone.iterdir() if p.name not in {*PACKAGE_TOP_LEVEL, ".git"})
        n_files = _zip_tree(clone, out)
    problems = _check_zip(out)
    if problems:
        out.unlink()
        for p in problems:
            log.error("zip: %s", p)
        return 1
    size_mb = out.stat().st_size / 1e6
    print(
        f"Wrote {out} ({n_files} files, {size_mb:.1f} MB) from {sha[:7]}; left out: {', '.join(left_out) or 'nothing'}"
    )
    return 0


def _bench_records(cfg: Settings, n: int, seed: int) -> list[dict[str, Any]]:
    intake, _ = _labelled_split(cfg, "holdout")
    sample = intake.sample(n=n, replace=n > len(intake), random_state=seed)
    return [r.model_dump(mode="json") for r in records_from_frame(sample)]


def cmd_bench(args: argparse.Namespace) -> int:
    """POST holdout records to /api/triage one at a time; write p50/p95 to results/latency.json."""
    import httpx

    logging.getLogger("httpx").setLevel(logging.WARNING)  # one INFO line per request otherwise
    cfg = get_settings()
    if not cfg.data_path("intake_train").is_file():
        log.error("bench needs the data pack (holdout records) in %s", cfg.resolved_data_dir)
        return 1
    records = _bench_records(cfg, args.n, args.seed)
    wall, pipeline_ms = [], []
    params = {"enqueue": str(not args.no_enqueue).lower()}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        if args.url:
            client: Any = httpx.Client(base_url=args.url, timeout=30)
            mode = f"HTTP server at {args.url}"
        else:
            from fastapi.testclient import TestClient

            from nexus.api import create_app

            client = TestClient(create_app(db_path=Path(tmp) / "bench.db")).__enter__()
            mode = "in-process ASGI (TestClient), temp database"
        try:
            for rec in records:
                t0 = time.perf_counter()
                resp = client.post("/api/triage", json=rec, params=params)
                wall.append((time.perf_counter() - t0) * 1000)
                resp.raise_for_status()
                pipeline_ms.append(float(resp.json()["latency_ms"]))
            models = str(resp.json()["versions"].get("models", ""))
        finally:
            client.__exit__(None, None, None)
    w, pl = np.array(wall), np.array(pipeline_ms)
    report = {
        "endpoint": "POST /api/triage", "n": len(wall), "mode": mode, "enqueue_and_audit": not args.no_enqueue,
        "explain": True, "records": f"holdout sample, seed {args.seed}", "git_sha": _git_sha(),
        "config_hash": cfg.config_hash, "models": models, "measured": datetime.now().isoformat(timespec="seconds"),
        "p50_ms": round(float(np.percentile(w, 50)), 2), "p95_ms": round(float(np.percentile(w, 95)), 2),
        "p99_ms": round(float(np.percentile(w, 99)), 2), "max_ms": round(float(w.max()), 2),
        "pipeline_p50_ms": round(float(np.percentile(pl, 50)), 2), "pipeline_p95_ms": round(float(np.percentile(pl, 95)), 2),
        "note": "p*_ms: client wall time per request; pipeline_*: TriageResult.latency_ms (stages only, "
                "without HTTP, explanation, queue and audit)",
    }  # fmt: skip
    out = Path(args.out) if args.out else cfg.resolved_results_dir / "latency.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"{report['n']} requests: p50 {report['p50_ms']} ms, p95 {report['p95_ms']} ms, max {report['max_ms']} ms -> {out}"
    )
    return 0


def ladder_markdown(cfg: Settings) -> str:
    """The score ladder as a markdown table (official evaluator, holdout unless the split says otherwise)."""
    path = cfg.resolved_results_dir / "ladder.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8", newline=""))) if path.is_file() else []
    lines = [
        "| Run | Split | Primary | Emergency recall | Safety | Dept acc | Flag F1 | ABSTAIN rate | Notes |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        nums = [
            f"{float(r[k]):.4f}"
            for k in ("primary", "recall", "safety", "dept_acc", "flag_f1", "abstain_rate")
        ]
        lines.append(
            f"| `{r['run_id']}` | {r['split']} | {' | '.join(nums)} | {r['notes'].replace('|', '/')} |"
        )
    return "\n".join(lines) + "\n"


def cmd_ladder(args: argparse.Namespace) -> int:
    table = ladder_markdown(get_settings())
    if not args.update_readme:
        sys.stdout.write(table)
        return 0
    readme = Path(args.readme)
    text = readme.read_text(encoding="utf-8")
    if not README_LADDER.search(text):
        log.error("%s has no <!-- ladder:start --> ... <!-- ladder:end --> block", readme)
        return 1
    readme.write_text(README_LADDER.sub(lambda m: m.group(1) + table + m.group(2), text), encoding="utf-8")
    print(f"Updated the ladder table in {readme}")
    return 0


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
    pkg = sub.add_parser("package", help="build <team-id>_H1.zip from a fresh clone of HEAD")
    pkg.add_argument("--team-id", required=True)
    pkg.add_argument("--out", help="zip path (default: <repo>/<team-id>_H1.zip)")
    pkg.add_argument("--repo", default=str(FULL_CODE_DIR.parent), help=argparse.SUPPRESS)
    pkg.set_defaults(func=cmd_package)
    bench = sub.add_parser("bench", help="latency of POST /api/triage over holdout records")
    bench.add_argument("--n", type=int, default=1000)
    bench.add_argument("--seed", type=int, default=0)
    bench.add_argument("--url", help="a running server (default: in-process app with a temp database)")
    bench.add_argument("--no-enqueue", action="store_true", help="skip the queue + audit write")
    bench.add_argument("--out", help="default: results/latency.json")
    bench.set_defaults(func=cmd_bench)
    ladder = sub.add_parser("ladder", help="print results/ladder.csv as markdown")
    ladder.add_argument("--update-readme", action="store_true", help="rewrite the README's ladder block")
    ladder.add_argument("--readme", default=str(FULL_CODE_DIR.parent / "README.md"), help=argparse.SUPPRESS)
    ladder.set_defaults(func=cmd_ladder)
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    code: int = args.func(args)
    return code
