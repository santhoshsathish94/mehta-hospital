"""Comprehensive clinical boundary, provenance, standards & offline-resilience tests."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from backend.server import CompanionRuntime
from features.ai_understanding.provider_protocol import verify_and_ground_fact_box
from shared.standards import build_fhir_r4_patient_bundle


def test_hms_is_strictly_readonly_and_rejects_writes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEHTA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEHTA_SCANS_DIR", str(tmp_path / "scans"))
    monkeypatch.setenv("AI_PROVIDER", "verified_layout_ocr")

    rt = CompanionRuntime()
    guard = rt.hms.verify_readonly_guard()
    assert guard["readonly_verified"] is True
    assert guard["pragma_query_only"] is True
    assert guard["write_attempt_rejected"] is True

    with pytest.raises(sqlite3.OperationalError):
        rt.hms.execute_raw_for_guard_test("DELETE FROM hms_patients WHERE patient_id = 'MH-014825'")


def test_coordinate_gate_suppresses_unverified_boxes() -> None:
    measured = [
        {"line_id": "L01", "text": "Hemoglobin (Hb) : 11.8 g/dL", "bbox_px": {"x": 60, "y": 240, "w": 520, "h": 24, "page_w": 800, "page_h": 1040}}
    ]
    ok_box, ok_src = verify_and_ground_fact_box(
        source_excerpt="Hemoglobin (Hb) : 11.8 g/dL",
        cited_line_ids=["L01"],
        measured_lines=measured,
        default_coord_source="pdf_text",
    )
    assert ok_box is not None and ok_src == "pdf_text"

    # Hallucinated excerpt that does NOT match cited line -> box MUST be suppressed!
    bad_box, bad_src = verify_and_ground_fact_box(
        source_excerpt="Serum Potassium : 4.2 mmol/L",
        cited_line_ids=["L01"],
        measured_lines=measured,
        default_coord_source="vlm_grounded",
    )
    assert bad_box is None and bad_src == "none"


def test_human_review_preserves_original_ai_value_and_relink_joins_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MEHTA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEHTA_SCANS_DIR", str(tmp_path / "scans"))
    monkeypatch.setenv("AI_PROVIDER", "verified_layout_ocr")

    rt = CompanionRuntime()
    assert rt.ai_service is not None

    # Dedup / T=0 clubbing cache increments on repeat extraction of unchanged scan
    doc1 = rt.doc_store.get_document("DOC-MH014825-01")
    assert doc1 is not None
    rt.ai_service.extract_document(doc1, allow_dedup_cache=True)
    assert rt.ai_status_dict()["clubbed_cache_hits"] >= 1

    facts = rt.ai_service.list_patient_facts("MH-014825")
    assert len(facts) >= 5
    assert all(f["review_status"] == "ai_unreviewed" for f in facts)

    # Clinician corrects a value -> original_ai_value MUST remain intact!
    target = next(f for f in facts if f["label"] == "Temperature")
    orig_val = target["original_ai_value"]
    corrected = rt.ai_service.correct_fact(
        fact_id=target["fact_id"],
        new_value="38.8",
        reviewer="Dr. Premkumar L K",
        note="Re-read axillary mercury chart line 1",
    )
    assert corrected["value"] == "38.8"
    assert corrected["original_ai_value"] == orig_val
    assert corrected["review_status"] == "human_corrected"

    # Mismatched batch scan DOC-MH014825-12 (HbA1c 7.6%) is held out of MH-014825 facts,
    # and automatically joins MH-014902 once MRD re-links the document!
    mh14825_labels = {f["label"] for f in rt.ai_service.list_patient_facts("MH-014825")}
    assert "HbA1c (HPLC)" not in mh14825_labels

    rt.doc_store.relink_document_patient(
        doc_id="DOC-MH014825-12",
        new_patient_id="MH-014902",
        actor="MRD Officer Karthik R.",
        reason="Printed slip header belongs to MH-014902 Lakshmi Narayanan",
    )
    mh14902_labels = {f["label"] for f in rt.ai_service.list_patient_facts("MH-014902")}
    assert "HbA1c (HPLC)" in mh14902_labels


def test_offline_queue_and_fhir_r4_abdm_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEHTA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEHTA_SCANS_DIR", str(tmp_path / "scans"))
    monkeypatch.setenv("AI_PROVIDER", "verified_layout_ocr")

    rt = CompanionRuntime()
    assert rt.ai_service is not None
    rt.ai_service.set_runtime_mode(mode="offline")
    assert rt.ai_status_dict()["state"] == "offline"

    svg_scan = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 1040">'
        '<text id="L01" data-line-id="L01" data-bbox-px="50,200,500,24">SpO2: 99 % on Room Air</text>'
        '</svg>'
    ).encode("utf-8")
    new_doc = rt.doc_store.ingest_uploaded_document(
        patient_id="MH-014825",
        title="Offline Scanned Nursing Sheet",
        doc_type="Initial Assessment",
        raw_bytes=svg_scan,
        filename="offline_scan.svg",
        captured_by="Nurse Revathi S.",
    )
    q_res = rt.ai_service.on_document_ingested(new_doc)
    assert q_res["status"] == "queued_offline"
    assert rt.ai_status_dict()["queued_count"] == 1

    replayed = rt.ai_service.process_offline_queue()
    assert replayed["processed"] == 1
    assert rt.ai_status_dict()["queued_count"] == 0
    assert rt.ai_status_dict()["state"] == "online"

    # Verify HL7 FHIR R4 / NRCeS ABDM Bundle generation
    bundle_ctx = rt.get_patient_bundle("MH-014825")
    fhir = build_fhir_r4_patient_bundle(
        bundle_ctx["patient"],
        bundle_ctx["documents"],
        bundle_ctx["extracted_facts"],
    )
    assert fhir["resourceType"] == "Bundle"
    resource_types = {e["resource"]["resourceType"] for e in fhir["entry"]}
    assert {"Organization", "Patient", "Encounter", "DocumentReference", "Observation"}.issubset(resource_types)
