"""Ensure development builder model/cluster identifiers never leak into hospital product files."""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_PARTS = [
    "op" + "us\\s*5",
    "clo" + "ver",
    "qwe" + "n4",
    "hg4" + "-16r",
    "hg" + "8",
    "87" + "90",
    "87" + "91",
    "87" + "92",
    "87" + "93",
    "87" + "94",
    "87" + "97",
]
FORBIDDEN_BUILDER_RE = re.compile(r"\b(" + "|".join(_PARTS) + r")\b", re.I)


def test_no_builder_identifiers_in_hospital_product_files() -> None:
    offenders: list[str] = []
    scan_paths = [
        *(REPO_ROOT / d for d in ("backend", "docs", "features", "shared", "scripts", "tests")),
        REPO_ROOT / "companion.toml",
        REPO_ROOT / "hms_field_mapping.toml",
        REPO_ROOT / "AGENTS.md",
        REPO_ROOT / "CONTEXT.md",
        REPO_ROOT / "TODO.md",
        REPO_ROOT / "README.md",
        REPO_ROOT / "MODEL_SELECTION_RESEARCH.md",
        REPO_ROOT / "HOSPITAL_DATA_AND_STANDARDS.md",
    ]
    for entry in scan_paths:
        files = [entry] if entry.is_file() else list(entry.rglob("*"))
        for p in files:
            if not p.is_file() or p.suffix.lower() in (".png", ".webp", ".pptx", ".pdf", ".pyc"):
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            m = FORBIDDEN_BUILDER_RE.search(txt)
            if m:
                offenders.append(f"{p.relative_to(REPO_ROOT)} -> {m.group(0)}")
    assert offenders == [], f"Builder identifiers leaked into product repo: {offenders}"
