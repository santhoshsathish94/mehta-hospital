"""Minimal SQLite connection & immutable append-only audit helpers (stdlib only).

Enforces append-only `audit_history` via SQLite `BEFORE UPDATE` and `BEFORE DELETE`
triggers (`RAISE(ABORT, ...)`), ensuring audit records cannot be altered or erased.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

IST = timezone(timedelta(hours=5, minutes=30))

AUDIT_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS audit_history (
    audit_id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    patient_id TEXT,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT,
    note TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_patient ON audit_history(patient_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_history(entity_type, entity_id);

CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
BEFORE UPDATE ON audit_history
BEGIN
    SELECT RAISE(ABORT, 'audit_history is append-only: UPDATE forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
BEFORE DELETE ON audit_history
BEGIN
    SELECT RAISE(ABORT, 'audit_history is append-only: DELETE forbidden');
END;
"""


def utc_now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def connect_companion_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.executescript(AUDIT_SCHEMA_SQL)
    return conn


def append_audit(
    conn: sqlite3.Connection,
    *,
    entity_type: str,
    entity_id: str,
    patient_id: str | None,
    action: str,
    actor: str,
    before_obj: Any = None,
    after_obj: Any = None,
    note: str = "",
    created_at: str | None = None,
) -> str:
    audit_id = f"AUD-{uuid.uuid4().hex[:10].upper()}"
    conn.execute(
        """
        INSERT INTO audit_history (
            audit_id, entity_type, entity_id, patient_id, action, actor,
            before_json, after_json, note, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            audit_id,
            entity_type,
            entity_id,
            patient_id,
            action,
            actor,
            json.dumps(before_obj, ensure_ascii=False) if before_obj is not None else None,
            json.dumps(after_obj, ensure_ascii=False) if after_obj is not None else None,
            note,
            created_at or utc_now_iso(),
        ),
    )
    return audit_id


def list_audit_events(
    conn: sqlite3.Connection,
    patient_id: str | None = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    if patient_id:
        rows = conn.execute(
            "SELECT * FROM audit_history WHERE patient_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (patient_id, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM audit_history ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out: List[Dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        item["before"] = json.loads(item["before_json"]) if item.get("before_json") else None
        item["after"] = json.loads(item["after_json"]) if item.get("after_json") else None
        out.append(item)
    return out
