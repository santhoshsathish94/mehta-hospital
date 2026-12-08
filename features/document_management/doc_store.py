"""Document management layer for Mehta Hospital Companion (Zero AI dependencies).

Invariants:
1. `documents` table contains ZERO AI columns — works identically with `AI_PROVIDER=off`.
2. Original uploaded/scanned bytes are stored in git-ignored `runtime_scans_dir` (`data/scans`),
   preserved unmodified, and verified across EVERY page via `page_sha256s_json`.
3. Uploaded SVGs are checked to block active script/event/DTD payloads.
4. Search snippets use XSS-safe sentinel markers (`\x01MARK_OPEN\x01` / `\x01MARK_CLOSE\x01`).
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional

from shared.db import append_audit, connect_companion_db, utc_now_iso
from shared.standards import ABDM_HI_TYPE_BY_DOCTYPE
from .sample_scans import extract_svg_measured_lines

DOCUMENT_TYPES: tuple[str, ...] = (
    "Initial Assessment",
    "Doctor's Note",
    "Prescription",
    "Laboratory Report",
    "Investigation Report",
    "Discharge Summary",
)

UHID_PATTERN = re.compile(r"\b(MH-\d{6})\b", re.IGNORECASE)
UNSAFE_SVG_RE = re.compile(
    r"(<\s*script\b|<\s*foreignObject\b|<\s*iframe\b|<\s*object\b|<\s*embed\b|<!ENTITY|<!DOCTYPE|\bon[a-z]+\s*=|javascript\s*:)",
    re.IGNORECASE,
)

MARK_OPEN = "\x01MARK_OPEN\x01"
MARK_CLOSE = "\x01MARK_CLOSE\x01"

DOCUMENTS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL,
    title TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    document_date TEXT NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 1,
    scan_path TEXT NOT NULL,
    scan_pages_json TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    page_sha256s_json TEXT NOT NULL,
    captured_by TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    intake_source TEXT NOT NULL DEFAULT 'patient_page',
    detected_header_uhid TEXT,
    needs_association_review INTEGER NOT NULL DEFAULT 0,
    suggested_patient_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_docs_patient ON documents(patient_id, document_date DESC, captured_at DESC);
CREATE INDEX IF NOT EXISTS idx_docs_review ON documents(needs_association_review);
"""

FTS5_TRIGRAM_SQL = """
CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
    doc_id UNINDEXED,
    patient_id,
    title,
    doc_type,
    body_text,
    tokenize='trigram'
);
"""

FTS5_UNICODE_SQL = """
CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
    doc_id UNINDEXED,
    patient_id,
    title,
    doc_type,
    body_text,
    tokenize='unicode61'
);
"""


def detect_deterministic_uhid(text_or_filename: str) -> Optional[str]:
    match = UHID_PATTERN.search(text_or_filename or "")
    return match.group(1).upper() if match else None


def validate_safe_svg(raw_bytes: bytes) -> None:
    decoded = raw_bytes.decode("utf-8", errors="replace")
    upper = decoded.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise ValueError("DTD / XML entity declarations are forbidden in SVG uploads")
    try:
        root = ET.fromstring(decoded)
    except ET.ParseError as exc:
        raise ValueError("Malformed SVG XML rejected") from exc

    forbidden_tags = {"script", "foreignobject", "iframe", "object", "embed"}
    for elem in root.iter():
        local_tag = elem.tag.split("}")[-1].lower()
        if local_tag in forbidden_tags:
            raise ValueError(f"Forbidden active SVG element <{local_tag}> rejected")
        for attr_k, attr_v in elem.attrib.items():
            local_attr = attr_k.split("}")[-1].lower()
            if local_attr.startswith("on"):
                raise ValueError(f"Forbidden SVG event attribute '{local_attr}' rejected")
            compact_val = re.sub(r"[\s\x00-\x1f]+", "", attr_v or "").lower()
            if any(
                bad in compact_val
                for bad in ("javascript:", "vbscript:", "data:text/html", "data:image/svg")
            ):
                raise ValueError("Forbidden executable or nested SVG URI in attribute rejected")


class DocumentStore:
    def __init__(
        self,
        companion_db_path: Path,
        runtime_scans_dir: Path,
        demo_scans_dir: Optional[Path] = None,
    ) -> None:
        self.companion_db_path = Path(companion_db_path).resolve()
        self.runtime_scans_dir = Path(runtime_scans_dir).resolve()
        self.demo_scans_dir = Path(demo_scans_dir).resolve() if demo_scans_dir else self.runtime_scans_dir
        self.runtime_scans_dir.mkdir(parents=True, exist_ok=True)

        conn = connect_companion_db(self.companion_db_path)
        try:
            conn.executescript(DOCUMENTS_SCHEMA_SQL)
            try:
                conn.executescript(FTS5_TRIGRAM_SQL)
                self.fts_tokenizer = "trigram"
            except Exception:
                conn.executescript(FTS5_UNICODE_SQL)
                self.fts_tokenizer = "unicode61"
            conn.commit()
        finally:
            conn.close()

    def _resolve_scan_path(self, rel_url: str) -> Path:
        if rel_url.startswith("runtime-scans/"):
            name = rel_url.split("/", 1)[1]
            target = (self.runtime_scans_dir / name).resolve()
            if not target.is_relative_to(self.runtime_scans_dir):
                raise ValueError("Invalid runtime scan path")
            return target
        name = rel_url.replace("scans/", "", 1)
        cand_demo = (self.demo_scans_dir / name).resolve()
        if cand_demo.is_relative_to(self.demo_scans_dir) and cand_demo.exists():
            return cand_demo
        cand_rt = (self.runtime_scans_dir / name).resolve()
        if cand_rt.is_relative_to(self.runtime_scans_dir):
            return cand_rt
        raise ValueError("Invalid scan path")

    def _extract_rung0_body_text(self, scan_pages: List[str]) -> str:
        chunks: List[str] = []
        for rel in scan_pages:
            p = self._resolve_scan_path(rel)
            if not p.exists():
                continue
            suf = p.suffix.lower()
            raw = p.read_bytes()
            if suf == ".svg":
                lines = extract_svg_measured_lines(raw)
                if lines:
                    chunks.extend(ln["text"] for ln in lines)
                else:
                    chunks.append(raw.decode("utf-8", errors="ignore"))
            elif suf == ".txt":
                chunks.append(raw.decode("utf-8", errors="ignore"))
        return "\n".join(chunks)

    def _upsert_fts(self, conn: Any, doc_id: str, patient_id: str, title: str, doc_type: str, body_text: str) -> None:
        conn.execute("DELETE FROM documents_fts WHERE doc_id = ?", (doc_id,))
        conn.execute(
            "INSERT INTO documents_fts (doc_id, patient_id, title, doc_type, body_text) VALUES (?, ?, ?, ?, ?)",
            (doc_id, patient_id, title, doc_type, body_text),
        )

    def seed_from_manifest(self, manifest: List[Dict[str, Any]]) -> int:
        conn = connect_companion_db(self.companion_db_path)
        inserted = 0
        try:
            existing = {r["doc_id"] for r in conn.execute("SELECT doc_id FROM documents").fetchall()}
            for item in manifest:
                if item["doc_id"] in existing:
                    continue
                detected_uhid = detect_deterministic_uhid(item.get("patient_banner", ""))
                needs_rev = 1 if item.get("needs_association_review") else 0
                suggested_pid = item.get("suggested_patient_id")
                if not suggested_pid and detected_uhid and detected_uhid != item["patient_id"]:
                    needs_rev = 1
                    suggested_pid = detected_uhid
                doc_date = item["captured_at"][:10]
                pages_list = item.get("scan_pages", [item["scan_path"]])
                page_shas = item.get("page_sha256s") or [item["sha256"]]
                conn.execute(
                    """
                    INSERT INTO documents (
                        doc_id, patient_id, title, doc_type, document_date, page_count,
                        scan_path, scan_pages_json, sha256, page_sha256s_json, captured_by, captured_at,
                        intake_source, detected_header_uhid, needs_association_review, suggested_patient_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["doc_id"],
                        item["patient_id"],
                        item["title"],
                        item["doc_type"],
                        doc_date,
                        int(item.get("page_count", len(pages_list))),
                        item["scan_path"],
                        json.dumps(pages_list),
                        item["sha256"],
                        json.dumps(page_shas),
                        item["captured_by"],
                        item["captured_at"],
                        "batch_tray" if needs_rev else "patient_page",
                        detected_uhid,
                        needs_rev,
                        suggested_pid,
                    ),
                )
                body_txt = self._extract_rung0_body_text(pages_list)
                self._upsert_fts(conn, item["doc_id"], item["patient_id"], item["title"], item["doc_type"], body_txt)
                append_audit(
                    conn,
                    entity_type="document",
                    entity_id=item["doc_id"],
                    patient_id=item["patient_id"],
                    action="ingest_document",
                    actor=item["captured_by"],
                    after_obj={
                        "title": item["title"],
                        "doc_type": item["doc_type"],
                        "sha256": item["sha256"],
                        "page_sha256s": page_shas,
                        "needs_association_review": bool(needs_rev),
                    },
                    note="Original hospital scan preserved unmodified.",
                    created_at=item["captured_at"],
                )
                inserted += 1
            conn.commit()
            return inserted
        finally:
            conn.close()

    def ingest_uploaded_document(
        self,
        *,
        patient_id: str,
        title: str,
        doc_type: str,
        raw_bytes: bytes,
        filename: str,
        captured_by: str,
        document_date: Optional[str] = None,
        intake_source: str = "patient_page",
    ) -> Dict[str, Any]:
        if doc_type not in DOCUMENT_TYPES:
            raise ValueError(f"Unsupported doc_type: {doc_type}")
        if not raw_bytes:
            raise ValueError("Uploaded document bytes cannot be empty")
        if len(raw_bytes) > 10 * 1024 * 1024:
            raise ValueError("Uploaded file exceeds 10 MB hospital scan limit")

        ext = Path(filename).suffix.lower() or ".svg"
        if ext not in (".svg", ".png", ".jpg", ".jpeg", ".pdf", ".txt"):
            ext = ".bin"
        if ext == ".svg":
            validate_safe_svg(raw_bytes)

        doc_id = f"DOC-{patient_id.replace('-', '')}-{uuid.uuid4().hex[:6].upper()}"
        safe_name = f"{doc_id}_p1{ext}"
        dest = self.runtime_scans_dir / safe_name
        if dest.exists():
            raise FileExistsError("Immutable scan target already exists")
        dest.write_bytes(raw_bytes)
        sha256_hex = hashlib.sha256(raw_bytes).hexdigest()

        probe_text = filename
        if ext in (".svg", ".txt"):
            probe_text += "\n" + raw_bytes.decode("utf-8", errors="ignore")[:4000]
        detected_uhid = detect_deterministic_uhid(probe_text)
        needs_rev = 0
        suggested_pid = None
        if detected_uhid and detected_uhid != patient_id.upper():
            needs_rev = 1
            suggested_pid = detected_uhid

        now_iso = utc_now_iso()
        doc_dt = document_date or now_iso[:10]
        rel_path = f"runtime-scans/{safe_name}"

        conn = connect_companion_db(self.companion_db_path)
        try:
            conn.execute(
                """
                INSERT INTO documents (
                    doc_id, patient_id, title, doc_type, document_date, page_count,
                    scan_path, scan_pages_json, sha256, page_sha256s_json, captured_by, captured_at,
                    intake_source, detected_header_uhid, needs_association_review, suggested_patient_id
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    patient_id,
                    title.strip() or filename,
                    doc_type,
                    doc_dt,
                    rel_path,
                    json.dumps([rel_path]),
                    sha256_hex,
                    json.dumps([sha256_hex]),
                    captured_by,
                    now_iso,
                    intake_source,
                    detected_uhid,
                    needs_rev,
                    suggested_pid,
                ),
            )
            body_txt = self._extract_rung0_body_text([rel_path])
            self._upsert_fts(conn, doc_id, patient_id, title.strip() or filename, doc_type, body_txt)
            append_audit(
                conn,
                entity_type="document",
                entity_id=doc_id,
                patient_id=patient_id,
                action="ingest_document",
                actor=captured_by,
                after_obj={
                    "title": title,
                    "doc_type": doc_type,
                    "sha256": sha256_hex,
                    "intake_source": intake_source,
                    "needs_association_review": bool(needs_rev),
                    "suggested_patient_id": suggested_pid,
                },
                note="Scanned directly from patient page; original bytes preserved in local hospital store.",
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_document(doc_id)  # type: ignore[return-value]

    def _hydrate(self, row: Any) -> Dict[str, Any]:
        d = dict(row)
        d["scan_pages"] = json.loads(d.pop("scan_pages_json", "[]"))
        d["page_sha256s"] = json.loads(d.pop("page_sha256s_json", "[]"))
        d["needs_association_review"] = bool(d["needs_association_review"])
        std_meta = ABDM_HI_TYPE_BY_DOCTYPE.get(d.get("doc_type", ""))
        if std_meta:
            d["abdm_hi_type"] = std_meta["abdm_hi_type"]
            d["nabh_clause"] = std_meta["nabh_clause"]
            d["loinc_doc_code"] = std_meta["loinc_doc_code"]
        return d

    def get_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        conn = connect_companion_db(self.companion_db_path)
        try:
            row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
            return self._hydrate(row) if row else None
        finally:
            conn.close()

    def list_documents(
        self,
        *,
        patient_id: Optional[str] = None,
        doc_type: Optional[str] = None,
        needs_review_only: bool = False,
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM documents WHERE 1=1"
        params: List[Any] = []
        if patient_id:
            sql += " AND patient_id = ?"
            params.append(patient_id)
        if doc_type and doc_type.lower() != "all":
            sql += " AND doc_type = ?"
            params.append(doc_type)
        if needs_review_only:
            sql += " AND needs_association_review = 1"
        sql += " ORDER BY needs_association_review DESC, document_date DESC, captured_at DESC"
        conn = connect_companion_db(self.companion_db_path)
        try:
            return [self._hydrate(r) for r in conn.execute(sql, params).fetchall()]
        finally:
            conn.close()

    def verify_document_integrity(self, doc_id: str) -> Dict[str, Any]:
        doc = self.get_document(doc_id)
        if not doc:
            raise KeyError(f"Unknown doc_id: {doc_id}")
        expected_shas = doc.get("page_sha256s") or [doc["sha256"]]
        computed_shas: List[str] = []
        total_bytes = 0
        for rel in doc["scan_pages"]:
            disk_path = self._resolve_scan_path(rel)
            if not disk_path.is_file():
                computed_shas.append("missing")
                continue
            b = disk_path.read_bytes()
            total_bytes += len(b)
            computed_shas.append(hashlib.sha256(b).hexdigest())
        all_intact = computed_shas == expected_shas
        return {
            "doc_id": doc_id,
            "stored_sha256": doc["sha256"],
            "computed_sha256": computed_shas[0] if computed_shas else "",
            "stored_page_sha256s": expected_shas,
            "computed_page_sha256s": computed_shas,
            "pages_verified": len(computed_shas),
            "intact": all_intact,
            "bytes": total_bytes,
        }

    def get_page_bytes(self, doc_id: str, page_no: int = 1) -> bytes:
        doc = self.get_document(doc_id)
        if not doc:
            raise KeyError(f"Unknown doc_id: {doc_id}")
        pages = doc["scan_pages"]
        idx = max(0, min(page_no - 1, len(pages) - 1))
        return self._resolve_scan_path(pages[idx]).read_bytes()

    def reclassify_document(
        self,
        *,
        doc_id: str,
        new_doc_type: str,
        actor: str,
        note: str = "",
    ) -> Dict[str, Any]:
        if new_doc_type not in DOCUMENT_TYPES:
            raise ValueError(f"Unsupported doc_type: {new_doc_type}")
        conn = connect_companion_db(self.companion_db_path)
        try:
            row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
            if not row:
                raise KeyError(f"Unknown doc_id: {doc_id}")
            old_type = row["doc_type"]
            conn.execute(
                "UPDATE documents SET doc_type = ? WHERE doc_id = ?",
                (new_doc_type, doc_id),
            )
            conn.execute(
                "UPDATE documents_fts SET doc_type = ? WHERE doc_id = ?",
                (new_doc_type, doc_id),
            )
            append_audit(
                conn,
                entity_type="document",
                entity_id=doc_id,
                patient_id=row["patient_id"],
                action="reclassify_document",
                actor=actor,
                before_obj={"doc_type": old_type},
                after_obj={"doc_type": new_doc_type},
                note=note or f"Document type updated from {old_type} to {new_doc_type}.",
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_document(doc_id)  # type: ignore[return-value]

    def relink_document_patient(
        self,
        *,
        doc_id: str,
        new_patient_id: str,
        actor: str,
        reason: str,
    ) -> Dict[str, Any]:
        if not reason or not reason.strip():
            raise ValueError("A clear clinical/MRD reason is required when re-linking a document")
        conn = connect_companion_db(self.companion_db_path)
        try:
            row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
            if not row:
                raise KeyError(f"Unknown doc_id: {doc_id}")
            old_pid = row["patient_id"]
            if new_patient_id.strip().upper() == old_pid.upper():
                raise ValueError(f"Document {doc_id} is already linked to {old_pid}")
            hdr_uhid = row["detected_header_uhid"]
            override_warn = ""
            if hdr_uhid and hdr_uhid.upper() != new_patient_id.strip().upper():
                override_warn = f" [Header override: printed slip UHID was {hdr_uhid}]"
            conn.execute(
                """
                UPDATE documents
                SET patient_id = ?, needs_association_review = 0, suggested_patient_id = NULL
                WHERE doc_id = ?
                """,
                (new_patient_id, doc_id),
            )
            conn.execute(
                "UPDATE documents_fts SET patient_id = ? WHERE doc_id = ?",
                (new_patient_id, doc_id),
            )
            for pid_target in ({old_pid, new_patient_id}):
                append_audit(
                    conn,
                    entity_type="document",
                    entity_id=doc_id,
                    patient_id=pid_target,
                    action="relink_patient",
                    actor=actor,
                    before_obj={"patient_id": old_pid, "detected_header_uhid": hdr_uhid},
                    after_obj={"patient_id": new_patient_id},
                    note=reason.strip() + override_warn,
                )
            conn.commit()
        finally:
            conn.close()
        return self.get_document(doc_id)  # type: ignore[return-value]

    def search_documents_fts(
        self,
        query: str,
        *,
        patient_id: Optional[str] = None,
        limit: int = 25,
    ) -> List[Dict[str, Any]]:
        """Rung 0 deterministic full-text search via stdlib SQLite FTS5 (XSS-safe sentinel markers)."""
        q = (query or "").strip()
        if not q:
            return []
        conn = connect_companion_db(self.companion_db_path)
        try:
            safe_q = '"' + q.replace('"', '""') + '"'
            if len(q) < 3 and getattr(self, "fts_tokenizer", "") == "trigram":
                like_q = f"%{q}%"
                sql = """
                    SELECT d.*, substr(f.body_text, 1, 180) AS match_snippet
                    FROM documents_fts f
                    JOIN documents d ON d.doc_id = f.doc_id
                    WHERE (f.title LIKE ? OR f.body_text LIKE ?)
                """
                params: List[Any] = [like_q, like_q]
                if patient_id:
                    sql += " AND d.patient_id = ?"
                    params.append(patient_id)
                sql += " LIMIT ?"
                params.append(limit)
            else:
                sql = f"""
                    SELECT d.*, snippet(documents_fts, 4, '{MARK_OPEN}', '{MARK_CLOSE}', ' … ', 18) AS match_snippet
                    FROM documents_fts
                    JOIN documents d ON d.doc_id = documents_fts.doc_id
                    WHERE documents_fts MATCH ?
                """
                params = [safe_q]
                if patient_id:
                    sql += " AND d.patient_id = ?"
                    params.append(patient_id)
                sql += " ORDER BY bm25(documents_fts) LIMIT ?"
                params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                item = self._hydrate(r)
                item["match_snippet"] = r["match_snippet"]
                out.append(item)
            return out
        finally:
            conn.close()
