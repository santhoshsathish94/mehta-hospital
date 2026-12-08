"""Strictly read-only SQLite connector to the existing Hospital Management System (HMS).

Enforces two independent read-only guards on every connection:
1. SQLite URI `mode=ro` (OS/VFS level read-only file descriptor)
2. `PRAGMA query_only = ON` (SQLite statement-level write blocker)

Hospital Companion never registers patients or mutates HMS records.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional


class HMSReadOnlyConnector:
    def __init__(self, hms_db_path: Path) -> None:
        self.hms_db_path = Path(hms_db_path).resolve()
        if not self.hms_db_path.exists():
            raise FileNotFoundError(f"HMS database not found at {self.hms_db_path}")

    def _connect_ro(self) -> sqlite3.Connection:
        uri = f"{self.hms_db_path.as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON;")
        return conn

    def list_patients(
        self,
        *,
        status: Optional[str] = None,
        campus: Optional[str] = None,
        query: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        sql = """
            SELECT
                p.patient_id, p.full_name, p.age_display, p.sex, p.dob,
                p.blood_group, p.campus, p.phone_masked, p.known_allergies_hms,
                e.encounter_id, e.department, e.ward, e.bed, e.assigned_doctor,
                e.admission_status, e.admitted_at, e.discharged_at, e.visit_reason_hms
            FROM hms_patients p
            JOIN hms_encounters e ON e.patient_id = p.patient_id
            WHERE 1=1
        """
        params: List[Any] = []
        if status and status.lower() != "all":
            sql += " AND LOWER(e.admission_status) = LOWER(?)"
            params.append(status)
        if campus and campus.lower() != "all":
            sql += " AND LOWER(p.campus) = LOWER(?)"
            params.append(campus)
        if query and query.strip():
            q = f"%{query.strip()}%"
            sql += """ AND (
                p.patient_id LIKE ? OR
                p.full_name LIKE ? OR
                e.department LIKE ? OR
                e.assigned_doctor LIKE ? OR
                e.bed LIKE ?
            )"""
            params.extend([q, q, q, q, q])
        sql += """
            ORDER BY
                CASE e.admission_status
                    WHEN 'Admitted' THEN 0
                    WHEN 'OP Consultation' THEN 1
                    ELSE 2
                END,
                p.patient_id ASC
        """
        conn = self._connect_ro()
        try:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]
        finally:
            conn.close()

    def get_patient(self, patient_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect_ro()
        try:
            row = conn.execute(
                """
                SELECT
                    p.patient_id, p.full_name, p.age_display, p.sex, p.dob,
                    p.blood_group, p.campus, p.phone_masked, p.known_allergies_hms,
                    e.encounter_id, e.department, e.ward, e.bed, e.assigned_doctor,
                    e.admission_status, e.admitted_at, e.discharged_at, e.visit_reason_hms
                FROM hms_patients p
                JOIN hms_encounters e ON e.patient_id = p.patient_id
                WHERE p.patient_id = ?
                """,
                (patient_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def execute_raw_for_guard_test(self, sql: str) -> None:
        conn = self._connect_ro()
        try:
            conn.execute(sql)
        finally:
            conn.close()

    def verify_readonly_guard(self) -> Dict[str, Any]:
        conn = self._connect_ro()
        try:
            q_only = int(conn.execute("PRAGMA query_only;").fetchone()[0])
            write_blocked = False
            error_msg = ""
            try:
                conn.execute(
                    "UPDATE hms_patients SET full_name = 'MUTATION_TEST' WHERE patient_id = 'MH-014825'"
                )
            except sqlite3.OperationalError as exc:
                write_blocked = True
                error_msg = str(exc)
            patient_count = int(conn.execute("SELECT COUNT(*) FROM hms_patients").fetchone()[0])
            return {
                "readonly_verified": bool(q_only == 1 and write_blocked),
                "uri_mode": "ro",
                "pragma_query_only": q_only == 1,
                "write_attempt_rejected": write_blocked,
                "rejection_reason": error_msg,
                "hms_patients_synced": patient_count,
                "duplicate_registration_allowed": False,
            }
        finally:
            conn.close()
