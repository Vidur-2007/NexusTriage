"""Typed settings loaded from every YAML file under ``backend/config/``.

Inputs: the YAML files (A's typed sections plus B's and C's files, kept as plain dicts) and
``NEXUS_*`` environment variables (``NEXUS_CONFIG_DIR``, ``NEXUS_DATA_DIR``, ``NEXUS_MODELS_DIR``,
``NEXUS_RESULTS_DIR``, ``NEXUS_DB_PATH``).
Output: one immutable-by-convention ``Settings`` object with a short SHA-256 ``config_hash`` over the
YAML content, so every result and score can name the exact configuration that produced it.
``get_settings()`` is cached; ``reload_settings()`` clears the cache (``POST /api/config/reload``).
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from nexus.contracts import Level, LevelOrAbstain

BACKEND_DIR = Path(__file__).resolve().parent.parent
FULL_CODE_DIR = BACKEND_DIR.parent
DEFAULT_CONFIG_DIR = BACKEND_DIR / "config"
TOOLS_DIR = BACKEND_DIR / "tools"

# Top-level YAML files with a typed section here (owner A). Everything else is kept as a dict.
_TYPED_FILES = {"paths", "costs", "vitals", "rules", "departments", "policy", "demo"}
# Other known top-level files (owners B and C, plus the paper-form scan); missing files default to {}.
_DICT_FILES = {"models", "sim", "llm", "intake_form"}
# Sub-directories loaded as {file stem: content}: owner C (lexicon, text) and the feature packs
# (features/<name>.yaml, one per pack config; owners L1-L3, docs/specs/features/00-OVERALL-SPEC.md).
_DICT_DIRS = {"lexicon", "text", "features"}


class SplitRange(BaseModel):
    start: date
    end: date


class PathsConfig(BaseModel):
    data_dir: str
    models_dir: str
    results_dir: str
    submission_path: str
    files: dict[str, str]
    splits: dict[str, SplitRange]


class CostWeights(BaseModel):
    safety: float
    recall: float
    department: float
    red_flag_f1: float


class CostsConfig(BaseModel):
    missed_emergency: float
    under_per_level: float
    over_per_level: float
    over_cap: float
    abstain_assessable: float
    abstain_ok: float
    reference_level: Level
    missing_prediction_level: Level
    weights: CostWeights


class RangeConfig(BaseModel):
    plausible: tuple[float, float]


class BpConfig(RangeConfig):
    zero_is_missing: bool = True
    swap_if_systolic_lt_diastolic: bool = True


class TempConfig(RangeConfig):
    fahrenheit: tuple[float, float]
    decimal_slip_x10: tuple[float, float]
    decimal_slip_div10: tuple[float, float]


class DoubtRule(BaseModel):
    vital: Literal["bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct"]
    raw_range: tuple[float, float]
    factor: float
    critical_below: float
    note: str


class VitalsConfig(BaseModel):
    bp: BpConfig
    pulse_bpm: RangeConfig
    temp_c: TempConfig
    spo2_pct: RangeConfig
    escalate_on_doubt: list[DoubtRule] = Field(default_factory=list)


class Rule(BaseModel):
    id: str
    step: Literal["A", "B", "C", "D"]
    max_level: Level
    vital: str
    op: Literal["<", "<=", ">", ">=", "between", "in"]
    value: float | tuple[float, float] | None = None
    value_per_year: float = 0.0  # threshold = value + value_per_year x completed years (PALS)
    age_min: float | None = None
    age_max: float | None = None
    age_min_months: int | None = None
    age_max_months: int | None = None
    pregnant: bool | None = None
    requires_flag: str | None = None  # rule fires only if this RF_ code is in text.flags
    emits_flag: str | None = None
    reason: str
    primer_ref: str


class RulesConfig(BaseModel):
    rules: list[Rule]
    red_flag_codes: list[str]


class DepartmentsConfig(BaseModel):
    departments: list[str]
    emergency_department: str
    default_department: str
    paediatric_age_cutoff: float
    infant_paediatrics_below_years: float
    paediatrics_department: str
    medical_departments: list[str]
    medical_categories: list[str] = Field(default_factory=lambda: ["medical", "chest_tb"])
    obg_categories: list[str] = Field(default_factory=lambda: ["obg"])
    specialty_locked_categories: list[str]
    obg_department: str


class PolicyConfig(BaseModel):
    abstain_min_floor: int = 3
    condition_on_floor: bool = True
    drop_flags_when_level_ge_3: bool = True
    escalate_on_doubt: bool = True
    default_flag_threshold: float = 0.5
    llm_enabled: bool = False
    roles: list[str] = Field(default_factory=lambda: ["nurse", "doctor", "admin"])
    deescalation_requires_role: str = "doctor"
    override_requires_reason: bool = True
    pipeline_version: str = "1.0.0"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    queue_target_minutes: dict[str, float | None] = Field(default_factory=dict)
    batch_max_mb: float = 20.0


class DemoExpected(BaseModel):
    level: LevelOrAbstain
    department: str | None = None
    red_flags: list[str] | None = None


class DemoCaseConfig(BaseModel):
    id: int
    visit_id: str
    title: str
    shows: str
    expected: DemoExpected


class DemoConfig(BaseModel):
    cases: list[DemoCaseConfig] = Field(default_factory=list)


class Settings(BaseSettings):
    """Effective configuration. Directory overrides come from ``NEXUS_*`` environment variables."""

    model_config = SettingsConfigDict(env_prefix="NEXUS_", extra="ignore")

    config_dir: Path = DEFAULT_CONFIG_DIR
    data_dir: Path | None = None
    models_dir: Path | None = None
    results_dir: Path | None = None
    db_path: Path | None = None

    paths: PathsConfig
    costs: CostsConfig
    vitals: VitalsConfig
    rules: RulesConfig
    departments: DepartmentsConfig
    policy: PolicyConfig
    demo: DemoConfig = Field(default_factory=DemoConfig)
    models: dict[str, Any] = Field(default_factory=dict)
    sim: dict[str, Any] = Field(default_factory=dict)
    llm: dict[str, Any] = Field(default_factory=dict)
    intake_form: dict[str, Any] = Field(default_factory=dict)  # paper form layout + reader (nexus/scan)
    lexicon: dict[str, Any] = Field(default_factory=dict)
    text: dict[str, Any] = Field(default_factory=dict)
    features: dict[str, Any] = Field(default_factory=dict)  # config/features/<name>.yaml by stem
    extra: dict[str, Any] = Field(default_factory=dict)
    config_hash: str = ""

    def data_path(self, key: str) -> Path:
        """Absolute path of a pack file named in ``paths.yaml: files`` (e.g. ``"intake_train"``)."""
        return self.resolved_data_dir / self.paths.files[key]

    @property
    def resolved_data_dir(self) -> Path:
        return self.data_dir or (FULL_CODE_DIR / self.paths.data_dir).resolve()

    @property
    def resolved_models_dir(self) -> Path:
        return self.models_dir or (FULL_CODE_DIR / self.paths.models_dir).resolve()

    @property
    def resolved_results_dir(self) -> Path:
        return self.results_dir or (FULL_CODE_DIR / self.paths.results_dir).resolve()

    @property
    def resolved_db_path(self) -> Path:
        """SQLite file for the queue and audit log (``NEXUS_DB_PATH``; default backend/nexus.db)."""
        return self.db_path or BACKEND_DIR / "nexus.db"

    @property
    def submission_path(self) -> Path:
        return (FULL_CODE_DIR / self.paths.submission_path).resolve()


def _read_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_raw_config(config_dir: Path) -> dict[str, Any]:
    """Read every ``*.yaml`` under ``config_dir`` into one dict keyed by section."""
    raw: dict[str, Any] = {name: {} for name in _DICT_DIRS | {"extra"}}
    for path in sorted(config_dir.rglob("*.yaml")):
        rel = path.relative_to(config_dir)
        content = _read_yaml(path)
        if len(rel.parts) == 1 and path.stem in _TYPED_FILES | _DICT_FILES:
            raw[path.stem] = content
        elif len(rel.parts) == 2 and rel.parts[0] in _DICT_DIRS:
            raw[rel.parts[0]][path.stem] = content
        else:
            raw["extra"][rel.as_posix()] = content
    return raw


def compute_config_hash(raw: dict[str, Any]) -> str:
    """Short SHA-256 of the canonical JSON of all YAML content."""
    canonical = json.dumps(raw, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def load_settings(config_dir: Path | None = None) -> Settings:
    """Build ``Settings`` from the YAML files (not cached; use ``get_settings`` in app code)."""
    cdir = config_dir or Path(os.environ.get("NEXUS_CONFIG_DIR", DEFAULT_CONFIG_DIR))
    raw = load_raw_config(cdir)
    return Settings(config_dir=cdir, config_hash=compute_config_hash(raw), **raw)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached effective settings."""
    return load_settings()


def reload_settings() -> Settings:
    """Drop the cache and re-read the YAML files and environment; returns the new settings."""
    get_settings.cache_clear()
    return get_settings()
