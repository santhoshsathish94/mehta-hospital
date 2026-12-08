"""Local on-premises HTTP server for Mehta Hospital – Hospital Companion.

Runs cleanly on pure Python stdlib (`http.server` + `sqlite3`):
- Rung 0 (`0B` Core) is ALWAYS active: read-only HMS (`mode=ro` + `query_only=ON`),
  `DocumentStore` (`SHA-256` preservation, contextual linking, wrong-patient re-link),
  and `SQLite FTS5` full-text search across every scanned document.
- Optional AI Plug-In (`features.ai_understanding`) is loaded lazily ONLY when
  `config.ai_enabled` is True and the package is installed. With `AI_PROVIDER=off`
  (or before `feat/ai-understanding` is merged), the entire application runs smoothly
  with zero AI dependencies.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from features.document_management import (
    DOCUMENT_TYPES,
    DocumentStore,
    extract_svg_measured_lines,
    generate_all_scans,
)
from features.hms_readonly import HMSReadOnlyConnector, ensure_hms_seeded
from shared.config import CompanionConfig, load_config
from shared.db import connect_companion_db, list_audit_events
from shared.standards import (
    MEHTA_DOCTORS_DIRECTORY,
    MEHTA_HOSPITAL_PROFILE,
    UNIVERSAL_STANDARDS_SUMMARY,
    build_fhir_r4_patient_bundle,
)


class CompanionRuntime:
    def __init__(self, config: Optional[CompanionConfig] = None) -> None:
        self.config = config or load_config(REPO_ROOT)
        self.docs_dir = REPO_ROOT / "docs"
        ensure_hms_seeded(self.config.hms_db_path)
        self.hms = HMSReadOnlyConnector(self.config.hms_db_path)

        scan_manifest = generate_all_scans(self.config.scans_dir)
        self.doc_store = DocumentStore(self.config.companion_db_path, self.config.scans_dir)
        self.doc_store.seed_from_manifest(scan_manifest)

        # Optional AI plug-in: never required for core hospital operations
        self.ai_service: Any = None
        if self.config.ai_enabled:
            try:
                from features.ai_understanding import create_ai_service  # type: ignore[import-not-found]
                self.ai_service = create_ai_service(self.config, self.doc_store)
                self.ai_service.ensure_seeded()
            except ImportError:
                self.ai_service = None

    def ai_status_dict(self) -> Dict[str, Any]:
        if self.ai_service is None:
            return {
                "enabled": False,
                "provider": "off",
                "model_id": "None (Rung 0 Deterministic Core Only)",
                "model_version": "-",
                "state": "disabled",
                "queued_count": 0,
                "clubbed_cache_hits": 0,
                "rung_stats": {"rung0_native": len(self.doc_store.list_documents())},
            }
        return self.ai_service.status_dict()

    def build_bootstrap_payload(self) -> Dict[str, Any]:
        patients = self.hms.list_patients()
        all_docs = self.doc_store.list_documents()
        docs_by_pid: Dict[str, list] = {}
        review_docs = []
        for d in all_docs:
            docs_by_pid.setdefault(d["patient_id"], []).append(d)
            if d.get("needs_association_review"):
                review_docs.append(d)

        for p in patients:
            p_docs = docs_by_pid.get(p["patient_id"], [])
            p["document_count"] = len(p_docs)
            p["review_needed_count"] = sum(1 for x in p_docs if x.get("needs_association_review"))

        hms_guard = self.hms.verify_readonly_guard()
        conn = connect_companion_db(self.config.companion_db_path)
        try:
            recent_audit = list_audit_events(conn, limit=60)
        finally:
            conn.close()

        ai_payload: Dict[str, Any] = {
            "summaries_by_patient": {},
            "facts_by_patient": {},
            "runs": [],
        }
        if self.ai_service is not None and self.ai_status_dict().get("state") != "disabled":
            ai_payload = self.ai_service.export_all_patient_ai_views([p["patient_id"] for p in patients])

        return {
            "hospital": MEHTA_HOSPITAL_PROFILE,
            "doctors_directory": MEHTA_DOCTORS_DIRECTORY,
            "universal_standards": UNIVERSAL_STANDARDS_SUMMARY,
            "hms_field_mapping": self.hms.mapping,
            "hms_guard": hms_guard,
            "document_types": list(DOCUMENT_TYPES),
            "ai": self.ai_status_dict(),
            "patients": patients,
            "documents": all_docs,
            "review_queue_documents": review_docs,
            "ai_summaries_by_patient": ai_payload["summaries_by_patient"],
            "ai_facts_by_patient": ai_payload["facts_by_patient"],
            "extraction_runs": ai_payload["runs"],
            "audit_history": recent_audit,
        }

    def get_patient_bundle(self, patient_id: str) -> Dict[str, Any]:
        patient = self.hms.get_patient(patient_id)
        if not patient:
            raise KeyError(f"Unknown patient UHID: {patient_id}")
        docs = self.doc_store.list_documents(patient_id=patient_id)
        conn = connect_companion_db(self.config.companion_db_path)
        try:
            audit = list_audit_events(conn, patient_id=patient_id, limit=50)
        finally:
            conn.close()

        summary = None
        facts = []
        if self.ai_service is not None and self.ai_status_dict().get("state") != "disabled":
            summary = self.ai_service.get_patient_summary(patient_id)
            facts = self.ai_service.list_patient_facts(patient_id)

        return {
            "patient": patient,
            "documents": docs,
            "ai": self.ai_status_dict(),
            "ai_summary": summary,
            "extracted_facts": facts,
            "audit_history": audit,
        }


def make_handler(runtime: CompanionRuntime) -> type[BaseHTTPRequestHandler]:
    class CompanionHTTPHandler(BaseHTTPRequestHandler):
        def _send_json(self, obj: Any, status: int = 200) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def log_message(self, fmt: str, *args: Any) -> None:
            if os.environ.get("MEHTA_QUIET_HTTP") == "1":
                return
            super().log_message(fmt, *args)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            try:
                if path == "/api/bootstrap":
                    self._send_json(runtime.build_bootstrap_payload())
                    return
                if path == "/api/patients":
                    pts = runtime.hms.list_patients(
                        status=qs.get("status", [None])[0],
                        campus=qs.get("campus", [None])[0],
                        query=qs.get("q", [None])[0],
                    )
                    self._send_json({"patients": pts})
                    return
                if path.startswith("/api/patients/") and path.endswith("/fhir-bundle"):
                    pid = path.split("/")[3]
                    bundle_ctx = runtime.get_patient_bundle(pid)
                    fhir_bundle = build_fhir_r4_patient_bundle(
                        bundle_ctx["patient"],
                        bundle_ctx["documents"],
                        bundle_ctx["extracted_facts"],
                    )
                    self._send_json(fhir_bundle)
                    return
                if path.startswith("/api/patients/"):
                    pid = path.split("/")[3]
                    self._send_json(runtime.get_patient_bundle(pid))
                    return
                if path == "/api/search":
                    q = qs.get("q", [""])[0]
                    pid = qs.get("patient_id", [None])[0]
                    hits = runtime.doc_store.search_documents_fts(q, patient_id=pid)
                    self._send_json({"query": q, "hits": hits, "engine": f"SQLite FTS5 ({runtime.doc_store.fts_tokenizer})"})
                    return
                if path.startswith("/api/documents/") and path.endswith("/integrity"):
                    doc_id = path.split("/")[3]
                    self._send_json(runtime.doc_store.verify_document_integrity(doc_id))
                    return
                if path.startswith("/api/documents/") and path.endswith("/lines"):
                    doc_id = path.split("/")[3]
                    page_no = int(qs.get("page", ["1"])[0])
                    raw_b = runtime.doc_store.get_page_bytes(doc_id, page_no=page_no)
                    self._send_json({"doc_id": doc_id, "page": page_no, "lines": extract_svg_measured_lines(raw_b)})
                    return
                if path == "/api/hms/guard":
                    self._send_json(runtime.hms.verify_readonly_guard())
                    return

                # Serve static frontend & preserved scan assets from docs/
                rel = path.lstrip("/") or "index.html"
                if rel.startswith("scans/"):
                    target = (runtime.config.scans_dir / rel.replace("scans/", "")).resolve()
                    allowed_root = runtime.config.scans_dir.resolve()
                else:
                    target = (runtime.docs_dir / rel).resolve()
                    allowed_root = runtime.docs_dir.resolve()

                if not str(target).startswith(str(allowed_root)) or not target.is_file():
                    self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
                    return

                ctype, _ = mimetypes.guess_type(str(target))
                if target.suffix.lower() == ".svg":
                    ctype = "image/svg+xml; charset=utf-8"
                data = target.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", ctype or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except KeyError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json()
                if path == "/api/documents/upload":
                    pid = str(body["patient_id"]).strip()
                    if not runtime.hms.get_patient(pid):
                        self._send_json({"error": f"Unknown HMS patient_id: {pid}"}, status=HTTPStatus.BAD_REQUEST)
                        return
                    if body.get("content_base64"):
                        raw_bytes = base64.b64decode(body["content_base64"])
                    else:
                        text_body = (
                            str(body.get("text_content", "")).strip()
                            or "Scanned clinical observation sheet"
                        )
                        esc = (
                            text_body.replace("&", "&amp;")
                            .replace("<", "&lt;")
                            .replace(">", "&gt;")
                        )
                        svg_doc = (
                            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 1040" width="800" height="1040">'
                            '<rect width="800" height="1040" fill="#FCFDFF"/>'
                            '<rect x="18" y="18" width="764" height="1004" rx="10" fill="#FFFFFF" stroke="#3072C9" stroke-width="2"/>'
                            '<rect x="18" y="18" width="764" height="72" rx="10" fill="#3072C9"/>'
                            f'<text x="44" y="60" fill="#FFFFFF" font-family="Segoe UI, sans-serif" font-size="16" font-weight="700">'
                            f'DR. MEHTA\'S HOSPITALS · PATIENT PAGE SCAN ({pid})</text>'
                            f'<rect x="44" y="196" width="712" height="92" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-dasharray="4 3"/>'
                            f'<text id="L01" data-line-id="L01" data-bbox-px="52,216,696,28" x="58" y="236" fill="#142132" font-family="Segoe UI, sans-serif" font-size="14">{esc[:140]}</text>'
                            '</svg>'
                        )
                        raw_bytes = svg_doc.encode("utf-8")
                    doc = runtime.doc_store.ingest_uploaded_document(
                        patient_id=pid,
                        title=str(body.get("title") or "Scanned Ward Sheet"),
                        doc_type=str(body.get("doc_type") or "Doctor's Note"),
                        raw_bytes=raw_bytes,
                        filename=str(body.get("filename") or "ward_scan.svg"),
                        captured_by=str(body.get("actor") or "Staff Nurse Revathi S."),
                        document_date=body.get("document_date"),
                        intake_source=str(body.get("intake_source") or "patient_page"),
                    )
                    ai_run = None
                    if runtime.ai_service is not None and not doc.get("needs_association_review"):
                        ai_run = runtime.ai_service.on_document_ingested(doc)
                    self._send_json({"document": doc, "ai_run": ai_run}, status=HTTPStatus.CREATED)
                    return

                if path.startswith("/api/documents/") and path.endswith("/reclassify"):
                    doc_id = path.split("/")[3]
                    updated = runtime.doc_store.reclassify_document(
                        doc_id=doc_id,
                        new_doc_type=str(body["doc_type"]),
                        actor=str(body.get("actor") or "MRD Officer Karthik R."),
                        note=str(body.get("note") or ""),
                    )
                    self._send_json({"document": updated})
                    return

                if path.startswith("/api/documents/") and path.endswith("/relink"):
                    doc_id = path.split("/")[3]
                    new_pid = str(body["new_patient_id"]).strip()
                    if not runtime.hms.get_patient(new_pid):
                        self._send_json({"error": f"Unknown target HMS patient_id: {new_pid}"}, status=HTTPStatus.BAD_REQUEST)
                        return
                    updated = runtime.doc_store.relink_document_patient(
                        doc_id=doc_id,
                        new_patient_id=new_pid,
                        actor=str(body.get("actor") or "MRD Officer Karthik R."),
                        reason=str(body.get("reason") or ""),
                    )
                    if runtime.ai_service is not None:
                        runtime.ai_service.on_document_ingested(updated)
                    self._send_json({"document": updated})
                    return

                # Optional AI endpoints (return clean 409 when AI_PROVIDER=off)
                if path.startswith("/api/ai/"):
                    if runtime.ai_service is None:
                        self._send_json(
                            {"error": "AI layer is disabled (AI_PROVIDER=off). Core hospital workflows remain active."},
                            status=HTTPStatus.CONFLICT,
                        )
                        return
                    if path == "/api/ai/mode":
                        st = runtime.ai_service.set_runtime_mode(
                            mode=str(body["mode"]),
                            provider_override=body.get("provider"),
                            model_id_override=body.get("model_id"),
                        )
                        self._send_json({"ai": st})
                        return
                    if path == "/api/ai/process-queue":
                        res = runtime.ai_service.process_offline_queue()
                        self._send_json(res)
                        return
                    if path.endswith("/confirm"):
                        fact_id = path.split("/")[3]
                        f_out = runtime.ai_service.confirm_fact(
                            fact_id=fact_id,
                            reviewer=str(body.get("actor") or "Dr. Kumar"),
                        )
                        self._send_json({"fact": f_out})
                        return
                    if path.endswith("/correct"):
                        fact_id = path.split("/")[3]
                        f_out = runtime.ai_service.correct_fact(
                            fact_id=fact_id,
                            new_value=str(body["value"]),
                            reviewer=str(body.get("actor") or "Dr. Kumar"),
                            note=str(body.get("note") or ""),
                        )
                        self._send_json({"fact": f_out})
                        return

                self._send_json({"error": "Unknown endpoint"}, status=HTTPStatus.NOT_FOUND)
            except (KeyError, ValueError) as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    return CompanionHTTPHandler


def run_server(host: str = "127.0.0.1", port: int = 8840) -> None:
    runtime = CompanionRuntime()
    httpd = ThreadingHTTPServer((host, port), make_handler(runtime))
    print(f"Mehta Hospital Companion serving on http://{host}:{port} (AI enabled={runtime.config.ai_enabled})")
    httpd.serve_forever()


if __name__ == "__main__":
    p = int(os.environ.get("PORT", "8840"))
    run_server(port=p)
