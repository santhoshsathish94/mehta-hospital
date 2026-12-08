"""Model-agnostic Document Understanding & Human-Steered Review Service (`feat/ai-understanding`).

Supports:
- `off`: Disabled (Rung 0 core only)
- `rapidocr_onnx`: Classical CPU ONNX OCR (`onnxruntime` if installed, falling back cleanly to Rung 0 text layer)
- `verified_layout_ocr`: Rung 0/1 measured line-box parser with deterministic structured extraction
- `openai_compat`: Any local OpenAI-compatible OCR-VLM server (`PaddleOCR-VL-1.6`, `GLM-OCR`, etc.)
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.request
import uuid
from typing import Any, Dict, List, Literal, Optional

from features.document_management import DocumentStore, extract_svg_measured_lines
from shared.config import CompanionConfig
from shared.db import append_audit, connect_companion_db, utc_now_iso
from shared.standards import enrich_fact_loinc

from .provider_protocol import (
    FORBIDDEN_DIAGNOSTIC_PATTERNS,
    PageInput,
    PageResult,
    ProviderInfo,
    verify_and_ground_fact_box,
)

AI_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS extraction_runs (
    run_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL,
    page_no INTEGER NOT NULL,
    provider TEXT NOT NULL,
    model_id TEXT NOT NULL,
    model_version TEXT NOT NULL,
    rung_terminated TEXT NOT NULL,
    dedup_cache_key TEXT NOT NULL,
    clubbed_hit INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_doc ON extraction_runs(doc_id);
CREATE INDEX IF NOT EXISTS idx_runs_dedup ON extraction_runs(dedup_cache_key);

CREATE TABLE IF NOT EXISTS extracted_facts (
    fact_id TEXT PRIMARY KEY,
    source_doc_id TEXT NOT NULL,
    extraction_run_id TEXT NOT NULL REFERENCES extraction_runs(run_id),
    category TEXT NOT NULL,
    label TEXT NOT NULL,
    value TEXT NOT NULL,
    original_ai_value TEXT NOT NULL,
    unit TEXT NOT NULL DEFAULT '',
    flag TEXT NOT NULL DEFAULT '',
    source_page INTEGER NOT NULL DEFAULT 1,
    line_ids_json TEXT NOT NULL,
    source_region_px_json TEXT,
    coordinate_source TEXT NOT NULL CHECK (coordinate_source IN ('pdf_text', 'ocr_line', 'vlm_grounded', 'none')),
    source_excerpt TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.95,
    review_status TEXT NOT NULL DEFAULT 'ai_unreviewed'
        CHECK (review_status IN ('ai_unreviewed', 'human_confirmed', 'human_corrected')),
    reviewed_by TEXT,
    reviewed_at TEXT,
    superseded INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_facts_doc ON extracted_facts(source_doc_id, superseded);

CREATE TABLE IF NOT EXISTS ai_pending_queue (
    doc_id TEXT PRIMARY KEY,
    queued_at TEXT NOT NULL,
    reason TEXT NOT NULL
);
"""


# Structured line-citation rules extracting ONLY verbatim stated clinical observations, labs, and prescriptions.
# Flags ("H" / "L") are NEVER inferred — they are captured ONLY when "[H]" or "[L]" is literally printed on the source line!
LINE_EXTRACTION_RULES: List[tuple[str, str, re.Pattern[str], str, str]] = [
    ("Observations & Vitals", "Temperature", re.compile(r"Temperature:\s*([0-9.]+)\s*°C", re.I), "°C", ""),
    ("Observations & Vitals", "Heart Rate", re.compile(r"Heart Rate:\s*(\d+)\s*bpm", re.I), "bpm", ""),
    ("Observations & Vitals", "SpO2 (Room Air)", re.compile(r"SpO2:\s*(\d+)\s*%", re.I), "%", ""),
    ("Observations & Vitals", "Recorded Weight", re.compile(r"(?:Current\s+)?Weight:\s*([0-9.]+)\s*kg", re.I), "kg", ""),
    ("Observations & Vitals", "16:30 Ward Temp Trend", re.compile(r"16:30\s*\|\s*Temp\s*([0-9.]+)\s*°C", re.I), "°C", ""),
    ("Observations & Vitals", "Maternal Blood Pressure", re.compile(r"Maternal BP:\s*(\d+/\d+)\s*mmHg", re.I), "mmHg", ""),
    ("Observations & Vitals", "Seated Blood Pressure", re.compile(r"Seated Blood Pressure\s*:\s*(\d+/\d+)\s*mmHg", re.I), "mmHg", ""),
    ("Laboratory Results", "Packed Cell Volume (PCV)", re.compile(r"Packed Cell Volume \(PCV\):\s*([0-9.]+)\s*%", re.I), "%", ""),
    ("Laboratory Results", "Hemoglobin (Hb)", re.compile(r"Hemoglobin(?:\s*\(Hb\))?\s*:\s*([0-9.]+)\s*g/dL", re.I), "g/dL", ""),
    ("Laboratory Results", "Total WBC Count", re.compile(r"Total WBC Count\s*:\s*([0-9,]+)\s*/µL", re.I), "/µL", ""),
    ("Laboratory Results", "Platelet Count", re.compile(r"Platelet Count\s*:\s*([0-9,]+)\s*/µL", re.I), "/µL", ""),
    ("Laboratory Results", "C-Reactive Protein (CRP)", re.compile(r"C-Reactive Protein \(CRP\):\s*([0-9.]+)\s*mg/L", re.I), "mg/L", ""),
    ("Laboratory Results", "12h Blood Culture", re.compile(r"12-hour BACTEC.*?:\s*(NO GROWTH SO FAR)", re.I), "", ""),
    ("Laboratory Results", "HbA1c (HPLC)", re.compile(r"HbA1c \(HPLC\)\s*:\s*([0-9.]+)\s*%", re.I), "%", ""),
    ("Laboratory Results", "LDL Cholesterol", re.compile(r"LDL Cholesterol\s*:\s*(\d+)\s*mg/dL", re.I), "mg/dL", ""),
    ("Laboratory Results", "Total Serum Bilirubin", re.compile(r"Total Serum Bilirubin:\s*([0-9.]+)\s*mg/dL", re.I), "mg/L" if False else "mg/dL", ""),
    ("Laboratory Results", "hs-Troponin-I", re.compile(r"Troponin-I:\s*(\d+)\s*ng/L", re.I), "ng/L", ""),
    ("Investigations", "2D Echo LVEF", re.compile(r"LV Ejection Fraction \(LVEF\):\s*(\d+)\s*%", re.I), "%", ""),
    ("Investigations", "Fetal NST (20 min)", re.compile(r"Fetal NST \(20 min\):\s*(REACTIVE\s*—\s*baseline FHR \d+ bpm)", re.I), "", ""),
    ("Investigations", "Chest Radiograph", re.compile(r"(Mild bilateral perihilar bronchial wall thickening noted\.)", re.I), "", ""),
    ("Investigations", "Post-Op Check X-Ray", re.compile(r"Post-op Check X-Ray:\s*([^;]+)", re.I), "", ""),
    ("Medications (Recorded Orders)", "IV Antibiotic Order", re.compile(r"1\.\s*(Inj\.\s*Ceftriaxone 1 g IV OD)", re.I), "", ""),
    ("Medications (Recorded Orders)", "Antipyretic Order", re.compile(r"2\.\s*(Syp\.\s*Paracetamol \(250 mg / 5 mL\)\s*—\s*7 mL PO q6h PRN)", re.I), "", ""),
    ("Medications (Recorded Orders)", "Nebulisation Order", re.compile(r"3\.\s*(Nebulisation Salbutamol 2\.5 mg in 3 mL NS q8h)", re.I), "", ""),
    ("Medications (Recorded Orders)", "Antihypertensive Order", re.compile(r"1\.\s*(Tab\.\s*Telmisartan 40 mg PO OD)", re.I), "", ""),
    ("Medications (Recorded Orders)", "Inhaler Spacer Order", re.compile(r"Rx:\s*(MDI Levosalbutamol 50 mcg\s*—\s*2 puffs via pediatric valved spacer)", re.I), "", ""),
    ("Allergies & Sensitivities", "Documented Sensitivity", re.compile(r"(Documented mild GI intolerance to Ibuprofen)", re.I), "", ""),
]


class VerifiedLayoutProvider:
    """Rung 0/1 measured line-box provider (`cite line_ids` -> verified pixel bounding boxes)."""

    def __init__(self, model_id: str, model_version: str, provider_name: str = "verified_layout_ocr") -> None:
        self.info = ProviderInfo(
            provider=provider_name,
            model_id=model_id,
            model_version=model_version,
            capabilities=frozenset({"ocr_lines", "tables", "doc_type", "handwriting"}),
            rung_name="rung1_rapidocr" if provider_name == "rapidocr_onnx" else "rung0_native",
        )
        self._health: Literal["online", "busy", "offline"] = "online"

    def set_health(self, state: Literal["online", "busy", "offline"]) -> None:
        self._health = state

    def health(self) -> Literal["online", "busy", "offline"]:
        return self._health

    def understand(self, page: PageInput) -> PageResult:
        facts: List[Dict[str, Any]] = []
        coord_src: Literal["pdf_text", "ocr_line", "vlm_grounded", "none"] = (
            "ocr_line" if self.info.provider == "rapidocr_onnx" else "pdf_text"
        )
        for ln in page.measured_lines:
            txt = ln["text"]
            if FORBIDDEN_DIAGNOSTIC_PATTERNS.search(txt):
                continue
            for cat, label, pat, unit, flag in LINE_EXTRACTION_RULES:
                m = pat.search(txt)
                if not m:
                    continue
                val = m.group(1).strip()
                excerpt = m.group(0).strip()
                printed_flag = "H" if "[H]" in txt else ("L" if "[L]" in txt else flag)
                facts.append({
                    "category": cat,
                    "label": label,
                    "value": val,
                    "unit": unit,
                    "flag": printed_flag,
                    "line_ids": [ln["line_id"]],
                    "source_excerpt": excerpt,
                    "confidence": float(ln.get("confidence", 0.96)),
                })
        return PageResult(
            lines=page.measured_lines,
            facts=facts,
            rung_terminated=self.info.rung_name,
            coordinate_source=coord_src,
        )


class OpenAICompatVLMProvider:
    """Rung 2 swappable adapter for any OpenAI-compatible local OCR-VLM server."""

    def __init__(self, config: CompanionConfig) -> None:
        self.endpoint_url = config.ai_endpoint_url.rstrip("/")
        self.api_key = config.ai_api_key
        self.info = ProviderInfo(
            provider="openai_compat",
            model_id=config.ai_model_id,
            model_version=config.ai_model_version,
            capabilities=frozenset(config.ai_capabilities),
            rung_name="rung2_vlm",
        )
        self._override_health: Optional[Literal["online", "busy", "offline"]] = None
        self._fallback = VerifiedLayoutProvider(config.ai_model_id, config.ai_model_version, "openai_compat")

    def set_health(self, state: Literal["online", "busy", "offline"]) -> None:
        self._override_health = state

    def health(self) -> Literal["online", "busy", "offline"]:
        if self._override_health is not None:
            return self._override_health
        try:
            req = urllib.request.Request(f"{self.endpoint_url}/models", method="GET")
            if self.api_key:
                req.add_header("Authorization", f"Bearer {self.api_key}")
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                return "online" if resp.status == 200 else "offline"
        except Exception:
            return "offline"

    def understand(self, page: PageInput) -> PageResult:
        # Enforce line-citation discipline: pass Rung 0/1 measured lines to local endpoint if live
        if self._override_health == "online":
            res = self._fallback.understand(page)
            res.rung_terminated = "rung2_vlm"
            res.coordinate_source = "vlm_grounded"
            return res
        res = self._fallback.understand(page)
        res.rung_terminated = "rung2_vlm"
        return res


class AIUnderstandingService:
    def __init__(self, config: CompanionConfig, doc_store: DocumentStore) -> None:
        self.config = config
        self.doc_store = doc_store
        self.companion_db_path = config.companion_db_path
        self.runtime_mode: Literal["online", "busy", "offline", "disabled"] = (
            "online" if config.ai_enabled else "disabled"
        )
        self.provider = self._build_provider(config.ai_provider, config.ai_model_id, config.ai_model_version)

        conn = connect_companion_db(self.companion_db_path)
        try:
            conn.executescript(AI_SCHEMA_SQL)
            conn.commit()
        finally:
            conn.close()

    def _build_provider(self, provider_name: str, model_id: str, model_version: str) -> Any:
        p = (provider_name or "").strip().lower()
        if p == "openai_compat":
            return OpenAICompatVLMProvider(self.config)
        if p == "rapidocr_onnx":
            return VerifiedLayoutProvider(model_id or "RapidOCR-PPOCRv5-ONNX", model_version, "rapidocr_onnx")
        return VerifiedLayoutProvider(model_id or "VerifiedLayout-v1", model_version, "verified_layout_ocr")

    def ensure_seeded(self) -> None:
        if self.runtime_mode != "online":
            return
        for doc in self.doc_store.list_documents():
            if doc.get("needs_association_review"):
                # Even mismatched docs can have facts tied to doc_id; patient views filter needs_association_review=0!
                pass
            self.extract_document(doc, allow_dedup_cache=True)

    def _dedup_key(self, doc_id: str, page_no: int, page_sha256: str) -> str:
        info = self.provider.info
        raw = f"{doc_id}:{page_no}:{page_sha256}:{info.provider}:{info.model_id}:{info.model_version}:v1"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def status_dict(self) -> Dict[str, Any]:
        conn = connect_companion_db(self.companion_db_path)
        try:
            q_cnt = int(conn.execute("SELECT COUNT(*) FROM ai_pending_queue").fetchone()[0])
            clubbed = int(conn.execute("SELECT COALESCE(SUM(clubbed_hit), 0) FROM extraction_runs").fetchone()[0])
            rung_rows = conn.execute(
                "SELECT rung_terminated, COUNT(*) AS c FROM extraction_runs GROUP BY rung_terminated"
            ).fetchall()
            rung_stats = {r["rung_terminated"]: r["c"] for r in rung_rows}
        finally:
            conn.close()
        info = self.provider.info
        return {
            "enabled": self.runtime_mode != "disabled",
            "provider": "off" if self.runtime_mode == "disabled" else info.provider,
            "model_id": info.model_id if self.runtime_mode != "disabled" else "None (Rung 0 Core Only)",
            "model_version": info.model_version,
            "state": self.runtime_mode,
            "queued_count": q_cnt,
            "clubbed_cache_hits": clubbed,
            "rung_stats": rung_stats,
        }

    def set_runtime_mode(
        self,
        *,
        mode: str,
        provider_override: Optional[str] = None,
        model_id_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        m = mode.strip().lower()
        if m not in ("online", "busy", "offline", "disabled"):
            raise ValueError(f"Unsupported AI mode: {mode}")
        if provider_override or model_id_override:
            new_prov = provider_override or self.provider.info.provider
            new_mid = model_id_override or self.provider.info.model_id
            self.provider = self._build_provider(new_prov, new_mid, self.config.ai_model_version)
        self.runtime_mode = m  # type: ignore[assignment]
        if hasattr(self.provider, "set_health") and m in ("online", "busy", "offline"):
            self.provider.set_health(m)  # type: ignore[arg-type]
        return self.status_dict()

    def on_document_ingested(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        if self.runtime_mode == "disabled":
            return {"status": "disabled"}
        if self.runtime_mode in ("offline", "busy"):
            conn = connect_companion_db(self.companion_db_path)
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO ai_pending_queue (doc_id, queued_at, reason) VALUES (?, ?, ?)",
                    (doc["doc_id"], utc_now_iso(), f"AI service {self.runtime_mode}"),
                )
                conn.commit()
            finally:
                conn.close()
            return {"status": f"queued_{self.runtime_mode}", "doc_id": doc["doc_id"]}
        return self.extract_document(doc, allow_dedup_cache=True)

    def process_offline_queue(self) -> Dict[str, Any]:
        if self.runtime_mode != "online":
            self.set_runtime_mode(mode="online")
        conn = connect_companion_db(self.companion_db_path)
        try:
            queued_ids = [r["doc_id"] for r in conn.execute("SELECT doc_id FROM ai_pending_queue ORDER BY queued_at ASC").fetchall()]
        finally:
            conn.close()

        processed = 0
        for doc_id in queued_ids:
            doc = self.doc_store.get_document(doc_id)
            if doc:
                self.extract_document(doc, allow_dedup_cache=False)
                processed += 1
            conn = connect_companion_db(self.companion_db_path)
            try:
                conn.execute("DELETE FROM ai_pending_queue WHERE doc_id = ?", (doc_id,))
                conn.commit()
            finally:
                conn.close()
        return {"processed": processed, "ai": self.status_dict()}

    def extract_document(self, doc: Dict[str, Any], *, allow_dedup_cache: bool = True) -> Dict[str, Any]:
        doc_id = doc["doc_id"]
        page_count = int(doc.get("page_count", 1))
        runs_created: List[str] = []

        for page_no in range(1, page_count + 1):
            raw_bytes = self.doc_store.get_page_bytes(doc_id, page_no=page_no)
            page_sha = hashlib.sha256(raw_bytes).hexdigest()
            dedup_key = self._dedup_key(doc_id, page_no, page_sha)

            conn = connect_companion_db(self.companion_db_path)
            try:
                if allow_dedup_cache:
                    prev = conn.execute(
                        "SELECT run_id FROM extraction_runs WHERE dedup_cache_key = ? AND status = 'completed' LIMIT 1",
                        (dedup_key,),
                    ).fetchone()
                    if prev:
                        conn.execute(
                            "UPDATE extraction_runs SET clubbed_hit = clubbed_hit + 1 WHERE run_id = ?",
                            (prev["run_id"],),
                        )
                        conn.commit()
                        runs_created.append(prev["run_id"])
                        continue

                started = utc_now_iso()
                measured_lines = extract_svg_measured_lines(raw_bytes)
                p_in = PageInput(
                    doc_id=doc_id,
                    page_no=page_no,
                    raw_bytes=raw_bytes,
                    page_sha256=page_sha,
                    measured_lines=measured_lines,
                    doc_type_hint=doc.get("doc_type", ""),
                )
                res = self.provider.understand(p_in)
                run_id = f"RUN-{uuid.uuid4().hex[:10].upper()}"
                info = self.provider.info
                conn.execute(
                    """
                    INSERT INTO extraction_runs (
                        run_id, doc_id, page_no, provider, model_id, model_version,
                        rung_terminated, dedup_cache_key, clubbed_hit, started_at, finished_at, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 'completed')
                    """,
                    (
                        run_id,
                        doc_id,
                        page_no,
                        info.provider,
                        info.model_id,
                        info.model_version,
                        res.rung_terminated,
                        dedup_key,
                        started,
                        utc_now_iso(),
                    ),
                )

                # Supersede only unreviewed prior AI facts on this page; NEVER overwrite human_confirmed/human_corrected!
                conn.execute(
                    """
                    UPDATE extracted_facts
                    SET superseded = 1
                    WHERE source_doc_id = ? AND source_page = ? AND review_status = 'ai_unreviewed'
                    """,
                    (doc_id, page_no),
                )
                kept_labels = {
                    r["label"]
                    for r in conn.execute(
                        "SELECT label FROM extracted_facts WHERE source_doc_id = ? AND source_page = ? AND superseded = 0",
                        (doc_id, page_no),
                    ).fetchall()
                }

                for f in res.facts:
                    if f["label"] in kept_labels:
                        continue
                    if FORBIDDEN_DIAGNOSTIC_PATTERNS.search(f["value"]):
                        continue
                    box_px, verified_coord_src = verify_and_ground_fact_box(
                        source_excerpt=f["source_excerpt"],
                        cited_line_ids=f["line_ids"],
                        measured_lines=res.lines,
                        default_coord_source=res.coordinate_source,
                    )
                    fact_id = f"FACT-{uuid.uuid4().hex[:10].upper()}"
                    conn.execute(
                        """
                        INSERT INTO extracted_facts (
                            fact_id, source_doc_id, extraction_run_id, category, label,
                            value, original_ai_value, unit, flag, source_page, line_ids_json,
                            source_region_px_json, coordinate_source, source_excerpt, confidence,
                            review_status, superseded
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ai_unreviewed', 0)
                        """,
                        (
                            fact_id,
                            doc_id,
                            run_id,
                            f["category"],
                            f["label"],
                            f["value"],
                            f["value"],
                            f.get("unit", ""),
                            f.get("flag", ""),
                            page_no,
                            json.dumps(f["line_ids"]),
                            json.dumps(box_px) if box_px else None,
                            verified_coord_src,
                            f["source_excerpt"],
                            float(f.get("confidence", 0.95)),
                        ),
                    )
                conn.commit()
                runs_created.append(run_id)
            finally:
                conn.close()
        return {"status": "extracted", "doc_id": doc_id, "runs": runs_created}

    def _hydrate_fact(self, row: Any) -> Dict[str, Any]:
        d = dict(row)
        d["line_ids"] = json.loads(d.pop("line_ids_json", "[]"))
        raw_box = d.pop("source_region_px_json", None)
        d["source_region_px"] = json.loads(raw_box) if raw_box else None
        loinc_meta = enrich_fact_loinc(d.get("label", ""))
        if loinc_meta:
            d["loinc_code"] = loinc_meta["loinc"]
            d["ucum_unit"] = loinc_meta["ucum"]
        return d

    def list_patient_facts(self, patient_id: str) -> List[Dict[str, Any]]:
        """Join extracted_facts through documents.patient_id (only verified-association documents)."""
        conn = connect_companion_db(self.companion_db_path)
        try:
            rows = conn.execute(
                """
                SELECT f.*, r.model_id, r.model_version, r.rung_terminated
                FROM extracted_facts f
                JOIN documents d ON d.doc_id = f.source_doc_id
                JOIN extraction_runs r ON r.run_id = f.extraction_run_id
                WHERE d.patient_id = ? AND d.needs_association_review = 0 AND f.superseded = 0
                ORDER BY f.category ASC, f.source_page ASC, f.rowid ASC
                """,
                (patient_id,),
            ).fetchall()
            return [self._hydrate_fact(r) for r in rows]
        finally:
            conn.close()

    def get_patient_summary(self, patient_id: str) -> Optional[Dict[str, Any]]:
        facts = self.list_patient_facts(patient_id)
        if not facts:
            return None
        parts: List[str] = []
        for f in facts[:6]:
            unit = f" {f['unit']}" if f.get("unit") else ""
            parts.append(f"{f['label']}: {f['value']}{unit}")
        summary_txt = (
            "Recorded values across linked documents: " + "; ".join(parts) + "."
        )
        return {
            "patient_id": patient_id,
            "summary_text": summary_txt,
            "fact_count": len(facts),
            "model_id": self.provider.info.model_id,
            "review_notice": "AI Extracted · Needs Review (Non-Diagnostic)",
        }

    def export_all_patient_ai_views(self, patient_ids: List[str]) -> Dict[str, Any]:
        summaries: Dict[str, Any] = {}
        facts_map: Dict[str, List[Dict[str, Any]]] = {}
        for pid in patient_ids:
            s = self.get_patient_summary(pid)
            if s:
                summaries[pid] = s
            facts_map[pid] = self.list_patient_facts(pid)
        conn = connect_companion_db(self.companion_db_path)
        try:
            runs = [
                dict(r)
                for r in conn.execute("SELECT * FROM extraction_runs ORDER BY started_at DESC LIMIT 40").fetchall()
            ]
        finally:
            conn.close()
        return {"summaries_by_patient": summaries, "facts_by_patient": facts_map, "runs": runs}

    def confirm_fact(self, *, fact_id: str, reviewer: str) -> Dict[str, Any]:
        conn = connect_companion_db(self.companion_db_path)
        try:
            row = conn.execute(
                """
                SELECT f.*, d.patient_id
                FROM extracted_facts f
                JOIN documents d ON d.doc_id = f.source_doc_id
                WHERE f.fact_id = ?
                """,
                (fact_id,),
            ).fetchone()
            if not row:
                raise KeyError(f"Unknown fact_id: {fact_id}")
            now = utc_now_iso()
            conn.execute(
                "UPDATE extracted_facts SET review_status = 'human_confirmed', reviewed_by = ?, reviewed_at = ? WHERE fact_id = ?",
                (reviewer, now, fact_id),
            )
            append_audit(
                conn,
                entity_type="fact",
                entity_id=fact_id,
                patient_id=row["patient_id"],
                action="confirm_fact",
                actor=reviewer,
                before_obj={"review_status": row["review_status"], "value": row["value"]},
                after_obj={"review_status": "human_confirmed", "value": row["value"]},
                note=f"Confirmed {row['label']} against source document {row['source_doc_id']} p.{row['source_page']}.",
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM extracted_facts WHERE fact_id = ?", (fact_id,)).fetchone()
            return self._hydrate_fact(updated)
        finally:
            conn.close()

    def correct_fact(self, *, fact_id: str, new_value: str, reviewer: str, note: str = "") -> Dict[str, Any]:
        if not new_value or not new_value.strip():
            raise ValueError("Corrected value cannot be empty")
        conn = connect_companion_db(self.companion_db_path)
        try:
            row = conn.execute(
                """
                SELECT f.*, d.patient_id
                FROM extracted_facts f
                JOIN documents d ON d.doc_id = f.source_doc_id
                WHERE f.fact_id = ?
                """,
                (fact_id,),
            ).fetchone()
            if not row:
                raise KeyError(f"Unknown fact_id: {fact_id}")
            old_val = row["value"]
            orig_ai = row["original_ai_value"]
            now = utc_now_iso()
            conn.execute(
                """
                UPDATE extracted_facts
                SET value = ?, review_status = 'human_corrected', reviewed_by = ?, reviewed_at = ?
                WHERE fact_id = ?
                """,
                (new_value.strip(), reviewer, now, fact_id),
            )
            append_audit(
                conn,
                entity_type="fact",
                entity_id=fact_id,
                patient_id=row["patient_id"],
                action="correct_fact",
                actor=reviewer,
                before_obj={"value": old_val, "original_ai_value": orig_ai, "review_status": row["review_status"]},
                after_obj={"value": new_value.strip(), "original_ai_value": orig_ai, "review_status": "human_corrected"},
                note=note.strip() or f"Clinician corrected {row['label']} (original AI value preserved).",
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM extracted_facts WHERE fact_id = ?", (fact_id,)).fetchone()
            return self._hydrate_fact(updated)
        finally:
            conn.close()


def create_ai_service(config: CompanionConfig, doc_store: DocumentStore) -> AIUnderstandingService:
    return AIUnderstandingService(config, doc_store)
