"""POST /api/triage/batch (owner A): any pack-shaped CSV in, submission-format CSV out."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import Settings, get_settings
from nexus.output import SUB_COLS, validate_submission


@pytest.fixture
def client(synthetic_env: Settings, tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "batch.db")) as c:
        yield c


def _upload(client: TestClient, content: bytes, name: str = "new.csv") -> object:
    return client.post("/api/triage/batch", files={"file": (name, content, "text/csv")})


def test_batch_whole_file(client: TestClient, synthetic_env: Settings, tmp_path: Path) -> None:
    intake_path = synthetic_env.data_path("intake_train")
    resp = client.post(
        "/api/triage/batch", files={"file": ("intake.csv", intake_path.read_bytes(), "text/csv")}
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["rows"] == 200
    assert body["summary"]["n_rejected"] == 0
    assert sum(body["summary"]["levels"].values()) == 200
    assert body["summary"]["n_emergency"] == body["summary"]["levels"].get("1", 0) + body["summary"][
        "levels"
    ].get("2", 0)
    download = client.get(body["download_url"])
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/csv")
    out = tmp_path / "dl.csv"
    out.write_bytes(download.content)
    assert list(pd.read_csv(out).columns) == SUB_COLS
    assert validate_submission(out, intake_path, synthetic_env) == []
    audit = client.get("/api/audit").json()
    assert audit["entries"][0]["action"] == "batch"
    assert body["batch_id"] in audit["entries"][0]["reason"]


def test_batch_rejects_bad_rows_keeps_the_rest(client: TestClient, synthetic_env: Settings) -> None:
    df = pd.read_csv(synthetic_env.data_path("intake_train"), keep_default_na=False, na_values=[""]).head(5)
    df.columns = [c.upper() for c in df.columns]  # case-insensitive headers
    df["EXTRA_COLUMN"] = "ignored"
    df = df.drop(columns=["CURRENT_MEDICATIONS"])  # optional column missing
    df.loc[1, "SEX"] = "X"
    df = pd.concat([df, df.iloc[[0]]])  # duplicate visit_id
    body = _upload(client, df.to_csv(index=False).encode()).json()  # type: ignore[attr-defined]
    assert body["rows"] == 4
    assert body["summary"]["n_uploaded"] == 6
    rejected = body["summary"]["rejected"]
    assert [(r["row"], r["error"].split(":")[0]) for r in rejected] == [(2, "sex"), (6, "duplicate visit_id")]


@pytest.mark.parametrize(
    ("content", "detail"),
    [
        (b"visit_id,sex\nOPD-1,M\n", "missing required columns"),
        (b"", "not a readable"),
        ("visit_id\n\xff\xfe".encode("latin-1"), "not a readable"),
    ],
)
def test_batch_unreadable(client: TestClient, content: bytes, detail: str) -> None:
    resp = _upload(client, content)
    assert resp.status_code == 422  # type: ignore[attr-defined]
    assert detail in str(resp.json()["detail"])  # type: ignore[attr-defined]


def test_batch_all_rows_invalid(client: TestClient) -> None:
    csv = b"visit_id,arrival_ts,age_years,sex,arrival_mode\nOPD-1,2026-09-01T09:00:00,300,M,walk-in\n"
    resp = _upload(client, csv)
    assert resp.status_code == 422  # type: ignore[attr-defined]
    detail = resp.json()["detail"]  # type: ignore[attr-defined]
    assert detail["msg"] == "no valid rows"
    assert detail["rejected"][0]["error"].startswith("age_years")


def test_batch_size_limit(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings().policy, "batch_max_mb", 0.001)
    resp = _upload(client, b"x" * 2000)
    assert resp.status_code == 413  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    "batch_id", ["nope", "..%2F..%2Fladder", "20260101-000000-zzzzzz", "20260101-000000-abcdef"]
)
def test_batch_download_unknown(client: TestClient, batch_id: str) -> None:
    assert client.get(f"/api/triage/batch/{batch_id}.csv").status_code == 404


def test_batch_csv_with_bom(client: TestClient) -> None:
    csv = "\ufeffvisit_id,arrival_ts,age_years,sex,arrival_mode,chief_complaint\nOPD-BOM1,2026-09-01T09:00:00,40,F,walk-in,bukhar\n"
    body = _upload(client, csv.encode("utf-8")).json()  # type: ignore[attr-defined]
    assert body["rows"] == 1
