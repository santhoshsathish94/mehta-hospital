"""Shared configuration for Mehta Hospital Companion.

Reads environment variables and optional `companion.toml` using Python stdlib (`tomllib`).
Supports `AI_PROVIDER=none` (100% Zero-AI hospital mode — Pilot Steps 1–4),
`AI_PROVIDER=verified_layout_ocr` (verified SVG/layout line-box extractor), and
`AI_PROVIDER=openai_compat` (any local on-prem OCR/VLM server selected via benchmark bake-off).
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
    scans_dir: Path
    hms_db_path: Path
    companion_db_path: Path
    ai_provider: str = "verified_layout_ocr"
    ai_model_id: str = "PaddleOCR-VL-1.6-0.9B"
    ai_model_version: str = "2026.04"
    ai_endpoint_url: str = "http://127.0.0.1:8008/v1"
    ai_api_key: str = ""
    ai_capabilities: Tuple[str, ...] = ("ocr_lines", "tables", "doc_type", "handwriting")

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
    scans_dir = Path(os.environ.get("MEHTA_SCANS_DIR", str(repo_root / "docs" / "scans"))).resolve()
    hms_db = Path(os.environ.get("MEHTA_HMS_DB", str(data_dir / "existing_hms.sqlite3"))).resolve()
    comp_db = Path(os.environ.get("MEHTA_COMPANION_DB", str(data_dir / "companion.sqlite3"))).resolve()

    provider = os.environ.get("AI_PROVIDER", ai_toml.get("provider", "verified_layout_ocr")).strip()
    model_id = os.environ.get("AI_MODEL_ID", ai_toml.get("model_id", "PaddleOCR-VL-1.6-0.9B")).strip()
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
        scans_dir=scans_dir,
        hms_db_path=hms_db,
        companion_db_path=comp_db,
        ai_provider=provider,
        ai_model_id=model_id,
        ai_model_version=model_ver,
        ai_endpoint_url=endpoint,
        ai_api_key=api_key,
        ai_capabilities=caps,
    )
