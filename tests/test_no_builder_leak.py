"""Ensure development builder model/cluster identifiers never leak into hospital product code."""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PRODUCT_DIRS = ("backend", "docs", "features", "shared")
FORBIDDEN_BUILDER_RE = re.compile(r"\b(qwen4|8791|8792|8793|8794|8797|clover_lb_8790|vision_encoder\.hg8)\b", re.I)


def test_no_builder_identifiers_in_hospital_product_files() -> None:
    offenders: list[str] = []
    for folder in PRODUCT_DIRS:
        base = REPO_ROOT / folder
        for p in base.rglob("*"):
            if not p.is_file() or p.suffix.lower() in (".png", ".pyc"):
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            m = FORBIDDEN_BUILDER_RE.search(txt)
            if m:
                offenders.append(f"{p.relative_to(REPO_ROOT)} -> {m.group(0)}")
    assert offenders == [], f"Builder identifiers leaked into product code: {offenders}"
