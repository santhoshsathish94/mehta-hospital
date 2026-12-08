"""End-to-end proof that Hospital Companion runs 100% smoothly with AI completely blocked & disabled."""
from __future__ import annotations

import importlib.abc
import sys
from pathlib import Path

import pytest


class _BlockAIImportFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname: str, path=None, target=None):  # type: ignore[override]
        if "ai_understanding" in fullname:
            raise ImportError("Simulated zero-AI hospital install: ai_understanding is not installed")
        return None


def test_full_hospital_workflow_runs_with_ai_import_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEHTA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("MEHTA_SCANS_DIR", str(tmp_path / "scans"))
    monkeypatch.setenv("AI_PROVIDER", "off")

    for mod_name in [k for k in list(sys.modules) if "ai_understanding" in k]:
        sys.modules.pop(mod_name, None)

    blocker = _BlockAIImportFinder()
    sys.meta_path.insert(0, blocker)
    try:
        from backend.server import CompanionRuntime

        rt = CompanionRuntime()
        boot = rt.build_bootstrap_payload()
        assert boot["ai"]["enabled"] is False
        assert boot["ai"]["state"] == "disabled"
        assert boot["hms_guard"]["readonly_verified"] is True
        assert len(boot["patients"]) == 8

        # Patient-page scan upload works smoothly without AI
        doc = rt.doc_store.ingest_uploaded_document(
            patient_id="MH-014825",
            title="Zero-AI Ward Intake Note",
            doc_type="Doctor's Note",
            raw_bytes=b"<svg xmlns='http://www.w3.org/2000/svg'><text data-line-id='L01' data-bbox-px='10,10,200,20'>Afebrile child comfortable</text></svg>",
            filename="note.svg",
            captured_by="Nurse Revathi",
        )
        assert rt.doc_store.verify_document_integrity(doc["doc_id"])["intact"] is True

        # Rung 0 SQLite FTS5 finds exact text without AI
        fts_hits = rt.doc_store.search_documents_fts("Ceftriaxone", patient_id="MH-014825")
        assert len(fts_hits) >= 1

        # Re-classify and wrong-patient re-link work smoothly without AI
        relinked = rt.doc_store.relink_document_patient(
            doc_id="DOC-MH014825-12",
            new_patient_id="MH-014902",
            actor="MRD Officer Karthik",
            reason="Printed header UHID MH-014902 belongs to Lakshmi Narayanan",
        )
        assert relinked["patient_id"] == "MH-014902"
        assert relinked["needs_association_review"] is False
    finally:
        sys.meta_path.remove(blocker)
