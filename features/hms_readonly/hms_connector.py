"""Strictly read-only SQLite connector to the existing Hospital Management System (HMS)
with configurable column mapping (`hms_field_mapping.toml`).

Enforces two independent read-only guards on every connection:
1. SQLite URI `mode=ro` (OS/VFS level read-only file descriptor)
2. `PRAGMA query_only = ON` (SQLite statement-level write blocker)
"""
from __future__ import annotations

import re
import sqlite3
import tomllib
from pathlib import Path
from typing import Any, Dict, List, Optional


SAFE_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _safe_ident(name: str) -> str:
    if not SAFE_IDENT_RE.match(name):
        raise ValueError(f"Invalid SQL identifier in HMS mapping: {name!r}")
    return name


class HMSReadOnlyConnector:
    def __init__(self, hms_db_path: Path, mapping_toml_path: Optional[Path] = None) -> None:
        self.hms_db_path = Path(hms_db_path).resolve()
        if not self.hms_db_path.exists():
            raise FileNotFoundError(f"HMS database not found at {self.hms_db_path}")

        default_map = self.hms_db_path.parents[1] / "hms_field_mapping.toml"
        self.mapping_path = mapping_toml_path or (default_map if default_map.exists() else None)
        self.mapping = self._load_mapping()

    def _load_mapping(self) -> Dict[str, Any]:
        base = {
            "source": {"adapter": "sqlite_readonly_view", "patients_view": "hms_patients", "encounters_view": "hms_encounters"},
            "patient_columns": {
                "patient_id": "patient_id",
                "full_name": "full_name",
                "age_display": "age_display",
                "sex": "sex",
                "dob": "dob",
                "blood_group": "blood_group",
                "campus": "campus",
                "phone_masked": "phone_masked",
                "known_allergies_hms": "known_allergies_hms",
                "abha_address": "abha_address",
            },
            "encounter_columns": {
                "encounter_id": "encounter_id",
                "department": "department",
                "ward": "ward",
                "room_category": "room_category",
                "bed": "bed",
                "assigned_doctor": "assigned_doctor",
                "admission_status": "admission_status",
                "icd10_code": "icd10_code",
            },
        }
        if self.mapping_path and self.mapping_path.exists():
            with self.mapping_path.open("rb") as f:
                loaded = tomllib.load(f)
            for k in ("source", "patient_columns", "encounter_columns"):
                if k in loaded:
                    base[k].update(loaded[k])
        return base

    def _connect_ro(self) -> sqlite3.Connection:
        uri = f"{self.hms_db_path.as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON;")
        return conn

    def _select_projection(self) -> str:
        pc = self.mapping["patient_columns"]
        ec = self.mapping["encounter_columns"]
        p_tbl = _safe_ident(self.mapping["source"]["patients_view"])
        e_tbl = _safe_ident(self.mapping["source"]["encounters_view"])
        return f"""
            SELECT
                p.{_safe_ident(pc['patient_id'])} AS patient_id,
                p.{_safe_ident(pc['full_name'])} AS full_name,
                p.{_safe_ident(pc['age_display'])} AS age_display,
                p.{_safe_ident(pc['sex'])} AS sex,
                p.{_safe_ident(pc['dob'])} AS dob,
                p.{_safe_ident(pc['blood_group'])} AS blood_group,
                p.{_safe_ident(pc['campus'])} AS campus,
                p.{_safe_ident(pc['phone_masked'])} AS phone_masked,
                p.{_safe_ident(pc['known_allergies_hms'])} AS known_allergies_hms,
                p.{_safe_ident(pc['abha_address'])} AS abha_address,
                e.{_safe_ident(ec['encounter_id'])} AS encounter_id,
                e.{_safe_ident(ec['department'])} AS department,
                e.{_safe_ident(ec['ward'])} AS ward,
                e.{_safe_ident(ec['room_category'])} AS room_category,
                e.{_safe_ident(ec['bed'])} AS bed,
                e.{_safe_ident(ec['assigned_doctor'])} AS assigned_doctor,
                e.{_safe_ident(ec['admission_status'])} AS admission_status,
                e.admitted_at,
                e.discharged_at,
                e.visit_reason_hms,
                e.{_safe_ident(ec['icd10_code'])} AS icd10_code
            FROM {p_tbl} p
            JOIN {e_tbl} e ON e.{_safe_ident(pc['patient_id'])} = p.{_safe_ident(pc['patient_id'])}
        """

    def list_patients(
        self,
        *,
        status: Optional[str] = None,
        campus: Optional[str] = None,
        query: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        sql = self._select_projection() + " WHERE 1=1"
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
                e.bed LIKE ? OR
                e.room_category LIKE ? OR
                e.icd10_code LIKE ?
            )"""
            params.extend([q, q, q, q, q, q, q])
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
                self._select_projection() + " WHERE p.patient_id = ?",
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
                "schema_adapter": self.mapping["source"]["adapter"],
            }
        finally:
            conn.close()
