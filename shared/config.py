"""Shared configuration for Mehta Hospital Companion.

Reads environment variables and optional `companion.toml` using Python stdlib (`tomllib`).
- Runtime uploads are stored in `data/scans` (git-ignored, DPDP-safe hospital storage),
  strictly separated from static demo fixtures in `docs/scans`.
- HMS demo seeding only runs when `demo_seed_hms` is True (`MEHTA_DEMO_SEED=1` or when
  no explicit external `MEHTA_HMS_DB` was pointed at a production database).
"""
from __future__ import annotations

import dataclasses
import os
import tomllib
from pathlib import Path
from typing import Tuple


@dataclasses.dataclass(frozen=True)
class CompanionConfig:
    data_dir: Path
    demo_scans_dir: Path
    runtime_scans_dir: Path
    hms_db_path: Path
    companion_db_path: Path
    demo_seed_hms: bool = True
    ai_provider: str = "verified_layout_ocr"  # "off" | "rapidocr_onnx" | "verified_layout_ocr" | "openai_compat"
    ai_model_id: str = "RapidOCR-PPOCRv5 + VerifiedLayout-v1"
    ai_model_version: str = "2026.04"
    ai_endpoint_url: str = "http://127.0.0.1:8008/v1"
    ai_api_key: str = ""
    ai_capabilities: Tuple[str, ...] = ("ocr_lines", "tables", "doc_type", "handwriting")

    @property
    def scans_dir(self) -> Path:
        """Runtime write directory for newly uploaded/scanned hospital documents."""
        return self.runtime_scans_dir

    @property
    def ai_enabled(self) -> bool:
        return self.ai_provider.strip().lower() not in ("", "none", "disabled", "off")


def load_config(root_dir: Path | None = None, toml_path: Path | None = None) -> CompanionConfig:
    repo_root = (root_dir or Path(__file__).resolve().parents[1]).resolve()
    cfg_file = toml_path or (repo_root / "companion.toml")
    ai_toml: dict = {}
    if cfg_file.exists():
        with cfg_file.open("rb") as f:
            parsed = tomllib.load(f)
            ai_toml = parsed.get("ai", {})

    data_dir = Path(os.environ.get("MEHTA_DATA_DIR", str(repo_root / "data"))).resolve()
    demo_scans_dir = Path(os.environ.get("MEHTA_DEMO_SCANS_DIR", str(repo_root / "docs" / "scans"))).resolve()
    runtime_scans_dir = Path(os.environ.get("MEHTA_SCANS_DIR", str(data_dir / "scans"))).resolve()

    explicit_hms = os.environ.get("MEHTA_HMS_DB")
    hms_db = Path(explicit_hms).resolve() if explicit_hms else (data_dir / "existing_hms.sqlite3").resolve()
    comp_db = Path(os.environ.get("MEHTA_COMPANION_DB", str(data_dir / "companion.sqlite3"))).resolve()

    # Never write/seed an explicitly configured external HMS path unless MEHTA_DEMO_SEED=1 is explicitly set
    demo_seed_env = os.environ.get("MEHTA_DEMO_SEED")
    if demo_seed_env is not None:
        demo_seed_hms = demo_seed_env.strip() == "1"
    else:
        demo_seed_hms = explicit_hms is None

    provider = os.environ.get("AI_PROVIDER", ai_toml.get("provider", "verified_layout_ocr")).strip()
    if provider.lower() in ("none", "disabled"):
        provider = "off"
    model_id = os.environ.get("AI_MODEL_ID", ai_toml.get("model_id", "RapidOCR-PPOCRv5 + VerifiedLayout-v1")).strip()
    model_ver = os.environ.get("AI_MODEL_VERSION", ai_toml.get("model_version", "2026.04")).strip()
    endpoint = os.environ.get("AI_ENDPOINT_URL", ai_toml.get("endpoint_url", "http://127.0.0.1:8008/v1")).strip()
    api_key = os.environ.get("AI_API_KEY", ai_toml.get("api_key", "")).strip()

    raw_caps = os.environ.get("AI_CAPABILITIES")
    if raw_caps is not None:
        caps = tuple(c.strip() for c in raw_caps.split(",") if c.strip())
    else:
        caps = tuple(ai_toml.get("capabilities", ["ocr_lines", "tables", "doc_type", "handwriting"]))

    return CompanionConfig(
        data_dir=data_dir,
        demo_scans_dir=demo_scans_dir,
        runtime_scans_dir=runtime_scans_dir,
        hms_db_path=hms_db,
        companion_db_path=comp_db,
        demo_seed_hms=demo_seed_hms,
        ai_provider=provider,
        ai_model_id=model_id,
        ai_model_version=model_ver,
        ai_endpoint_url=endpoint,
        ai_api_key=api_key,
        ai_capabilities=caps,
    )
