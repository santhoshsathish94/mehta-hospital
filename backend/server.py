"""Local on-premises HTTP server for Mehta Hospital – Hospital Companion.

Security & Clinical Safety Controls:
1. Production HMS safety: `ensure_hms_seeded` runs ONLY when `config.demo_seed_hms` is True
   and the database file does not yet exist; external `MEHTA_HMS_DB` is never opened writable.
2. CSRF & Content-Type defense: Every POST requires `Content-Type: application/json`,
   loopback/allowlisted `Origin`/`Host`, and a valid constant-time `X-CSRF-Token`.
3. Server-enforced Staff Role RBAC (`X-Staff-Role`) + verified staff roster actor attribution.
4. Uploaded files live in git-ignored `data/scans`, capped at 10 MB, SVG-sanitized, and served
   with `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; sandbox` + `nosniff`.
"""
from __future__ import annotations

import base64
import binascii
import hmac
import json
import mimetypes
import os
import secrets
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse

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

MAX_POST_BYTES = 10 * 1024 * 1024

STAFF_SESSION_ROSTER: Dict[str, Dict[str, Any]] = {
    "doctor": {
        "staff_id": "STF-DOC-104",
        "display_name": "Dr. Premkumar L K (Clinician Session)",
        "permissions": {"upload", "reclassify", "relink", "review_facts", "replay_queue"},
    },
    "nurse": {
        "staff_id": "STF-NRS-219",
        "display_name": "Staff Nurse Revathi S. / MRD Officer Karthik R.",
        "permissions": {"upload", "reclassify", "relink"},
    },
    "registration": {
        "staff_id": "STF-REG-042",
        "display_name": "Registration Desk (HMS Read-Only)",
        "permissions": set(),
    },
    "it": {
        "staff_id": "STF-IT-007",
        "display_name": "Hospital IT Administrator",
        "permissions": {"ai_admin", "replay_queue"},
    },
}


class CompanionRuntime:
    def __init__(self, config: Optional[CompanionConfig] = None) -> None:
        self.config = config or load_config(REPO_ROOT)
        self.docs_dir = (REPO_ROOT / "docs").resolve()
        self.csrf_token = secrets.token_urlsafe(24)

        if self.config.demo_seed_hms and not self.config.hms_db_path.exists():
            ensure_hms_seeded(self.config.hms_db_path)
        self.hms = HMSReadOnlyConnector(self.config.hms_db_path)

        scan_manifest = generate_all_scans(self.config.demo_scans_dir, overwrite=False)
        self.doc_store = DocumentStore(
            self.config.companion_db_path,
            self.config.runtime_scans_dir,
            demo_scans_dir=self.config.demo_scans_dir,
        )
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

    def build_fhir_for_patient(self, patient_id: str) -> Dict[str, Any]:
        bundle_ctx = self.get_patient_bundle(patient_id)

        def _load_first_page(doc_id: str) -> Optional[bytes]:
            try:
                return self.doc_store.get_page_bytes(doc_id, page_no=1)
            except Exception:
                return None

        return build_fhir_r4_patient_bundle(
            bundle_ctx["patient"],
            bundle_ctx["documents"],
            bundle_ctx["extracted_facts"],
            page_bytes_loader=_load_first_page,
        )

    def build_bootstrap_payload(self, include_precomputed_fhir: bool = False) -> Dict[str, Any]:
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

        payload: Dict[str, Any] = {
            "csrf_token": self.csrf_token,
            "staff_roster": {k: {"staff_id": v["staff_id"], "display_name": v["display_name"]} for k, v in STAFF_SESSION_ROSTER.items()},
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
        if include_precomputed_fhir:
            payload["fhir_bundles_by_patient"] = {
                p["patient_id"]: self.build_fhir_for_patient(p["patient_id"])
                for p in patients
            }
        return payload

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
    allowed_origins_env = {
        x.strip() for x in os.environ.get("MEHTA_ALLOWED_ORIGINS", "").split(",") if x.strip()
    }
    allowed_hosts_base = {"127.0.0.1", "localhost", "[::1]"} | {
        x.strip().lower() for x in os.environ.get("MEHTA_ALLOWED_HOSTS", "").split(",") if x.strip()
    }

    class CompanionHTTPHandler(BaseHTTPRequestHandler):
        def _check_host_header(self) -> bool:
            raw_host = (self.headers.get("Host") or "").strip().lower()
            if not raw_host:
                self._send_json({"error": "Missing Host header"}, status=HTTPStatus.FORBIDDEN)
                return False
            if raw_host.startswith("["):
                host_only = raw_host.split("]")[0] + "]"
            else:
                host_only = raw_host.split(":", 1)[0]
            if raw_host not in allowed_hosts_base and host_only not in allowed_hosts_base:
                self._send_json({"error": "Disallowed Host header (DNS rebinding guard)"}, status=HTTPStatus.FORBIDDEN)
                return False
            return True
        def _send_json(self, obj: Any, status: int = 200) -> None:
            if status >= 400 and getattr(self, "command", "") == "POST" and not getattr(self, "_body_consumed", False):
                try:
                    cl = int(self.headers.get("Content-Length") or "0")
                    if 0 < cl <= 65536:
                        _ = self.rfile.read(cl)
                    self._body_consumed = True
                except Exception:
                    pass
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(raw)

        def _verify_post_security_and_role(self, required_perm: str) -> Optional[str]:
            ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if ctype != "application/json":
                self._send_json({"error": "Content-Type must be application/json"}, status=HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
                return None

            origin = (self.headers.get("Origin") or "").strip()
            host = (self.headers.get("Host") or "").strip()
            if origin:
                parsed_o = urlparse(origin)
                origin_host = parsed_o.netloc
                if origin not in allowed_origins_env and origin_host != host:
                    self._send_json({"error": "Cross-origin request rejected"}, status=HTTPStatus.FORBIDDEN)
                    return None

            csrf_hdr = (self.headers.get("X-CSRF-Token") or "").strip()
            if not csrf_hdr or not hmac.compare_digest(csrf_hdr, runtime.csrf_token):
                self._send_json({"error": "Missing or invalid X-CSRF-Token"}, status=HTTPStatus.FORBIDDEN)
                return None

            role_key = (self.headers.get("X-Staff-Role") or "").strip().lower()
            if not role_key:
                self._send_json({"error": "Missing required X-Staff-Role header"}, status=HTTPStatus.FORBIDDEN)
                return None
            staff = STAFF_SESSION_ROSTER.get(role_key)
            if not staff or required_perm not in staff["permissions"]:
                self._send_json(
                    {"error": f"Role '{role_key}' is not authorized for '{required_perm}'"},
                    status=HTTPStatus.FORBIDDEN,
                )
                return None
            return str(staff["display_name"])

        def _read_json(self) -> Dict[str, Any]:
            raw_len = self.headers.get("Content-Length", "0")
            try:
                length = int(raw_len)
            except ValueError as exc:
                raise ValueError("Invalid Content-Length") from exc
            if length < 0 or length > MAX_POST_BYTES:
                raise OverflowError("Request payload exceeds 10 MB limit")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            self._body_consumed = True
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except Exception as exc:
                raise ValueError("Malformed JSON request body") from exc
            if not isinstance(parsed, dict):
                raise ValueError("JSON body must be an object")
            return parsed

        def log_message(self, fmt: str, *args: Any) -> None:
            if os.environ.get("MEHTA_QUIET_HTTP") == "1":
                return
            super().log_message(fmt, *args)

        def do_GET(self) -> None:
            if not self._check_host_header():
                return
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
                    pid = unquote(path.split("/")[3])
                    self._send_json(runtime.build_fhir_for_patient(pid))
                    return
                if path.startswith("/api/patients/"):
                    pid = unquote(path.split("/")[3])
                    self._send_json(runtime.get_patient_bundle(pid))
                    return
                if path == "/api/search":
                    q = qs.get("q", [""])[0]
                    pid = qs.get("patient_id", [None])[0]
                    hits = runtime.doc_store.search_documents_fts(q, patient_id=pid)
                    self._send_json({"query": q, "hits": hits, "engine": f"SQLite FTS5 ({runtime.doc_store.fts_tokenizer})"})
                    return
                if path.startswith("/api/documents/") and path.endswith("/integrity"):
                    doc_id = unquote(path.split("/")[3])
                    self._send_json(runtime.doc_store.verify_document_integrity(doc_id))
                    return
                if path.startswith("/api/documents/") and path.endswith("/lines"):
                    doc_id = unquote(path.split("/")[3])
                    try:
                        page_no = int(qs.get("page", ["1"])[0])
                        if page_no < 1:
                            raise ValueError("page must be >= 1")
                    except ValueError:
                        self._send_json({"error": "Query parameter 'page' must be a positive integer"}, status=HTTPStatus.BAD_REQUEST)
                        return
                    raw_b = runtime.doc_store.get_page_bytes(doc_id, page_no=page_no)
                    self._send_json({"doc_id": doc_id, "page": page_no, "lines": extract_svg_measured_lines(raw_b)})
                    return
                if path == "/api/hms/guard":
                    self._send_json(runtime.hms.verify_readonly_guard())
                    return

                # Serve static frontend & sandboxed scan files (case-insensitive prefix safe on Windows)
                rel = unquote(path.lstrip("/")) or "index.html"
                rel_low = rel.lower()
                is_scan_asset = False
                is_runtime_upload = False
                if rel_low.startswith("runtime-scans/"):
                    target = (runtime.config.runtime_scans_dir / rel.split("/", 1)[1]).resolve()
                    allowed_root = runtime.config.runtime_scans_dir.resolve()
                    is_scan_asset = True
                    is_runtime_upload = True
                elif rel_low.startswith("scans/"):
                    target = (runtime.config.demo_scans_dir / rel.split("/", 1)[1]).resolve()
                    allowed_root = runtime.config.demo_scans_dir.resolve()
                    is_scan_asset = True
                else:
                    target = (runtime.docs_dir / rel).resolve()
                    allowed_root = runtime.docs_dir.resolve()

                if not target.is_relative_to(allowed_root) or not target.is_file():
                    self._send_json({"error": "Resource not found"}, status=HTTPStatus.NOT_FOUND)
                    return

                ctype, _ = mimetypes.guess_type(str(target))
                if target.suffix.lower() == ".svg":
                    ctype = "image/svg+xml; charset=utf-8"
                    is_scan_asset = True
                data = target.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", ctype or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("X-Content-Type-Options", "nosniff")
                if is_scan_asset:
                    self.send_header(
                        "Content-Security-Policy",
                        "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; sandbox",
                    )
                if is_runtime_upload and qs.get("download", ["0"])[0] == "1":
                    self.send_header("Content-Disposition", f'attachment; filename="{target.name}"')
                self.end_headers()
                self.wfile.write(data)
            except KeyError:
                self._send_json({"error": "Requested record not found"}, status=HTTPStatus.NOT_FOUND)
            except Exception:
                self._send_json({"error": "Internal server error"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_POST(self) -> None:
            if not self._check_host_header():
                return
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                if path == "/api/documents/upload":
                    actor = self._verify_post_security_and_role("upload")
                    if not actor:
                        return
                    body = self._read_json()
                    pid = str(body["patient_id"]).strip()
                    if not runtime.hms.get_patient(pid):
                        self._send_json({"error": f"Unknown HMS patient_id: {pid}"}, status=HTTPStatus.BAD_REQUEST)
                        return
                    if body.get("content_base64"):
                        try:
                            raw_bytes = base64.b64decode(str(body["content_base64"]), validate=True)
                        except binascii.Error as exc:
                            raise ValueError("Invalid base64 upload content") from exc
                    else:
                        text_body = (
                            str(body.get("text_content", "")).strip()
                            or "Scanned clinical observation sheet"
                        )
                        esc = (
                            text_body.replace("&", "&amp;")
                            .replace("<", "&lt;")
                            .replace(">", "&gt;")
                            .replace('"', "&quot;")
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
                        captured_by=actor,
                        document_date=body.get("document_date"),
                        intake_source=str(body.get("intake_source") or "patient_page"),
                    )
                    ai_run = None
                    if runtime.ai_service is not None and not doc.get("needs_association_review"):
                        ai_run = runtime.ai_service.on_document_ingested(doc)
                    self._send_json({"document": doc, "ai_run": ai_run}, status=HTTPStatus.CREATED)
                    return

                if path.startswith("/api/documents/") and path.endswith("/reclassify"):
                    actor = self._verify_post_security_and_role("reclassify")
                    if not actor:
                        return
                    body = self._read_json()
                    doc_id = unquote(path.split("/")[3])
                    updated = runtime.doc_store.reclassify_document(
                        doc_id=doc_id,
                        new_doc_type=str(body["doc_type"]),
                        actor=actor,
                        note=str(body.get("note") or ""),
                    )
                    self._send_json({"document": updated})
                    return

                if path.startswith("/api/documents/") and path.endswith("/relink"):
                    actor = self._verify_post_security_and_role("relink")
                    if not actor:
                        return
                    body = self._read_json()
                    doc_id = unquote(path.split("/")[3])
                    new_pid = str(body["new_patient_id"]).strip()
                    if not runtime.hms.get_patient(new_pid):
                        self._send_json({"error": f"Unknown target HMS patient_id: {new_pid}"}, status=HTTPStatus.BAD_REQUEST)
                        return
                    updated = runtime.doc_store.relink_document_patient(
                        doc_id=doc_id,
                        new_patient_id=new_pid,
                        actor=actor,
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
                        actor = self._verify_post_security_and_role("ai_admin")
                        if not actor:
                            return
                        body = self._read_json()
                        st = runtime.ai_service.set_runtime_mode(
                            mode=str(body["mode"]),
                            provider_override=body.get("provider"),
                            model_id_override=body.get("model_id"),
                        )
                        self._send_json({"ai": st})
                        return
                    if path == "/api/ai/process-queue":
                        actor = self._verify_post_security_and_role("replay_queue")
                        if not actor:
                            return
                        _ = self._read_json()
                        res = runtime.ai_service.process_offline_queue()
                        self._send_json(res)
                        return
                    if path.startswith("/api/ai/facts/") and path.endswith("/confirm"):
                        actor = self._verify_post_security_and_role("review_facts")
                        if not actor:
                            return
                        _ = self._read_json()
                        fact_id = unquote(path.split("/")[4])
                        f_out = runtime.ai_service.confirm_fact(fact_id=fact_id, reviewer=actor)
                        self._send_json({"fact": f_out})
                        return
                    if path.startswith("/api/ai/facts/") and path.endswith("/correct"):
                        actor = self._verify_post_security_and_role("review_facts")
                        if not actor:
                            return
                        body = self._read_json()
                        fact_id = unquote(path.split("/")[4])
                        f_out = runtime.ai_service.correct_fact(
                            fact_id=fact_id,
                            new_value=str(body["value"]),
                            reviewer=actor,
                            note=str(body.get("note") or ""),
                        )
                        self._send_json({"fact": f_out})
                        return

                self._send_json({"error": "Unknown endpoint"}, status=HTTPStatus.NOT_FOUND)
            except OverflowError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            except (KeyError, ValueError) as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            except Exception:
                self._send_json({"error": "Internal server error"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)

    return CompanionHTTPHandler


def run_server(host: str = "127.0.0.1", port: int = 8840) -> None:
    runtime = CompanionRuntime()
    httpd = ThreadingHTTPServer((host, port), make_handler(runtime))
    print(f"Mehta Hospital Companion serving on http://{host}:{port} (AI enabled={runtime.config.ai_enabled})")
    httpd.serve_forever()


if __name__ == "__main__":
    p = int(os.environ.get("PORT", "8840"))
    run_server(port=p)
