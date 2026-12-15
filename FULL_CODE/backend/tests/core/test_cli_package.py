"""``python -m nexus package`` and ``bench`` (owner A). Packaging runs on a throwaway git repo."""

from __future__ import annotations

import json
import subprocess
import zipfile
from pathlib import Path

import pytest

from nexus import cli
from nexus.config import Settings
from nexus.output import write_submission
from nexus.pipeline import read_intake_csv, triage_frame

GIT = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "core.autocrlf=false"]


def _git(repo: Path, *args: str) -> None:
    subprocess.run([*GIT, "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path, synthetic_env: Settings) -> Path:
    """A committed repo with the submission layout plus things the zip must leave out."""
    root = tmp_path / "repo"
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / ".github" / "workflows" / "ci.yml").write_text("on: push\n")
    (root / "FULL_CODE" / "backend").mkdir(parents=True)
    (root / "FULL_CODE" / "backend" / "app.py").write_text("print('hi')\n")
    for name in ("README.md", "LICENSE", ".gitignore", "notes.txt"):
        (root / name).write_text("*.pyc\n" if name == ".gitignore" else f"{name}\n")
    results = triage_frame(read_intake_csv(synthetic_env.data_path("intake_test")))
    write_submission(results, root / "submission" / "H1_predictions.csv")
    _git(root, "init", "--quiet")
    _git(root, "add", "-A")
    _git(root, "commit", "--quiet", "-m", "init")
    return root


def _top_level(zip_path: Path) -> set[str]:
    with zipfile.ZipFile(zip_path) as zf:
        return {n.split("/", 1)[0] for n in zf.namelist()}


def test_package_builds_zip_from_head(repo: Path, tmp_path: Path) -> None:
    (repo / "FULL_CODE" / "uncommitted.txt").write_text("not in HEAD\n")
    out = tmp_path / "TEAM42_H1.zip"
    assert cli.main(["package", "--team-id", "TEAM42", "--repo", str(repo), "--out", str(out)]) == 0
    assert _top_level(out) == {"README.md", "submission", "FULL_CODE", ".gitignore", "LICENSE"}
    with zipfile.ZipFile(out) as zf:
        names = set(zf.namelist())
    assert "submission/H1_predictions.csv" in names
    assert "FULL_CODE/backend/app.py" in names
    assert "FULL_CODE/uncommitted.txt" not in names  # fresh clone of HEAD
    assert not any(n.startswith((".github", ".git/", "notes.txt")) for n in names)


def test_package_default_name(repo: Path) -> None:
    assert cli.main(["package", "--team-id", "T-1", "--repo", str(repo)]) == 0
    assert (repo / "T-1_H1.zip").is_file()


def test_package_refuses_invalid_submission(repo: Path, tmp_path: Path) -> None:
    sub = repo / "submission" / "H1_predictions.csv"
    lines = sub.read_text(encoding="utf-8").splitlines()
    sub.write_text("\n".join(lines[:-5]) + "\n", encoding="utf-8")  # 5 visits missing
    _git(repo, "commit", "--quiet", "-am", "break submission")
    out = tmp_path / "bad.zip"
    assert cli.main(["package", "--team-id", "TEAM42", "--repo", str(repo), "--out", str(out)]) == 1
    assert not out.exists()


@pytest.mark.parametrize("team_id", ["", "a b", "../x", "x" * 41])
def test_package_rejects_bad_team_id(repo: Path, team_id: str) -> None:
    assert cli.main(["package", "--team-id", team_id, "--repo", str(repo)]) == 1


def test_package_outside_a_repo(tmp_path: Path, synthetic_env: Settings) -> None:
    assert cli.main(["package", "--team-id", "T", "--repo", str(tmp_path)]) == 1


def test_bench_writes_latency(synthetic_env: Settings, tmp_path: Path) -> None:
    out = tmp_path / "latency.json"
    assert cli.main(["bench", "--n", "20", "--out", str(out)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["n"] == 20
    assert 0 < report["p50_ms"] <= report["p95_ms"] <= report["max_ms"]
    assert report["enqueue_and_audit"] is True


def test_ladder_markdown_and_readme_update(
    synthetic_env: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ladder = synthetic_env.resolved_results_dir / "ladder.csv"
    ladder.write_text(
        ",".join(cli.LADDER_COLUMNS) + "\n"
        + "r1,abc,cfg,stub,holdout,0.4275,0.679,0.3949,0.5239,0.0233,0.1227,note | with pipe\n",
        encoding="utf-8",
    )  # fmt: skip
    assert cli.main(["ladder"]) == 0
    out = capsys.readouterr().out
    assert "| `r1` | holdout | 0.4275 | 0.6790 |" in out
    assert "note / with pipe" in out
    readme = tmp_path / "README.md"
    readme.write_text(
        "# T\n<!-- ladder:start -->\nPLACEHOLDER-TABLE\n<!-- ladder:end -->\ntail\n", encoding="utf-8"
    )
    assert cli.main(["ladder", "--update-readme", "--readme", str(readme)]) == 0
    text = readme.read_text(encoding="utf-8")
    assert "PLACEHOLDER-TABLE" not in text
    assert "| `r1` |" in text
    assert text.endswith("<!-- ladder:end -->\ntail\n")
    readme.write_text("no markers\n", encoding="utf-8")
    assert cli.main(["ladder", "--update-readme", "--readme", str(readme)]) == 1
