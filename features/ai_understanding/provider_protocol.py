"""Minimal hot-swappable `DocumentUnderstandingProvider` protocol & coordinate gate."""
from __future__ import annotations

import dataclasses
import difflib
import re
from typing import Any, Dict, FrozenSet, List, Literal, Optional, Protocol


@dataclasses.dataclass(frozen=True)
class ProviderInfo:
    provider: str
    model_id: str
    model_version: str
    capabilities: FrozenSet[str]
    rung_name: str


@dataclasses.dataclass(frozen=True)
class PageInput:
    doc_id: str
    page_no: int
    raw_bytes: bytes
    page_sha256: str
    measured_lines: List[Dict[str, Any]]
    doc_type_hint: str = ""


@dataclasses.dataclass
class PageResult:
    lines: List[Dict[str, Any]]
    facts: List[Dict[str, Any]]
    rung_terminated: str
    coordinate_source: Literal["pdf_text", "ocr_line", "vlm_grounded", "none"]
    doc_type_suggestion: Optional[str] = None


class DocumentUnderstandingProvider(Protocol):
    info: ProviderInfo

    def health(self) -> Literal["online", "busy", "offline"]:
        ...

    def understand(self, page: PageInput) -> PageResult:
        ...


FORBIDDEN_DIAGNOSTIC_PATTERNS = re.compile(
    r"\b(diagnos(?:ed|is)\s+with\s+probable|prescribe\s+immediately|recommended\s+dose\s+mg/kg|start\s+empiric)\b",
    re.IGNORECASE,
)


def _norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def verify_and_ground_fact_box(
    *,
    source_excerpt: str,
    cited_line_ids: List[str],
    measured_lines: List[Dict[str, Any]],
    default_coord_source: Literal["pdf_text", "ocr_line", "vlm_grounded", "none"],
) -> tuple[Optional[Dict[str, int]], str]:
    """Enforce >= 0.90 substring/fuzzy match against cited Rung 0/1 lines before drawing any box."""
    if not cited_line_ids or not measured_lines:
        return None, "none"

    by_id = {ln["line_id"]: ln for ln in measured_lines if "line_id" in ln}
    matched = [by_id[lid] for lid in cited_line_ids if lid in by_id and by_id[lid].get("bbox_px")]
    if not matched:
        return None, "none"

    combined_text = _norm_text(" ".join(m["text"] for m in matched))
    excerpt_norm = _norm_text(source_excerpt)
    if not excerpt_norm:
        return None, "none"

    if excerpt_norm in combined_text:
        score = 1.0
    else:
        matcher = difflib.SequenceMatcher(None, excerpt_norm, combined_text)
        longest = matcher.find_longest_match(0, len(excerpt_norm), 0, len(combined_text))
        score = longest.size / max(len(excerpt_norm), 1)

    if score < 0.90:
        return None, "none"

    x0 = min(int(m["bbox_px"]["x"]) for m in matched)
    y0 = min(int(m["bbox_px"]["y"]) for m in matched)
    x1 = max(int(m["bbox_px"]["x"]) + int(m["bbox_px"]["w"]) for m in matched)
    y1 = max(int(m["bbox_px"]["y"]) + int(m["bbox_px"]["h"]) for m in matched)
    pw = int(matched[0]["bbox_px"].get("page_w", 800))
    ph = int(matched[0]["bbox_px"].get("page_h", 1040))
    return {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "page_w": pw, "page_h": ph}, default_coord_source
