"""Strictly read-only SQLite connector to the existing Hospital Management System (HMS)
with complete column remapping (`hms_field_mapping.toml`) across SELECT, JOIN, WHERE, and ORDER BY.

Enforces two independent read-only guards on every connection:
1. SQLite URI `mode=ro` (OS/VFS level read-only file descriptor)
2. `PRAGMA query_only = ON` (SQLite statement-level write blocker)
"""
from __future__ import annotations

import os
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

        env_map = os.environ.get("MEHTA_HMS_MAPPING")
        repo_map = Path(__file__).resolve().parents[2] / "hms_field_mapping.toml"
        resolved_default = Path(env_map).resolve() if env_map else (repo_map if repo_map.exists() else None)
        self.mapping_path = mapping_toml_path or resolved_default
        self.mapping = self._load_mapping()

    def _load_mapping(self) -> Dict[str, Any]:
        base: Dict[str, Any] = {
            "source": {
                "adapter": "sqlite_readonly_view",
                "patients_view": "hms_patients",
                "encounters_view": "hms_encounters",
            },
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
                "patient_id": "patient_id",
                "department": "department",
                "ward": "ward",
                "room_category": "room_category",
                "bed": "bed",
                "assigned_doctor": "assigned_doctor",
                "admission_status": "admission_status",
                "admitted_at": "admitted_at",
                "discharged_at": "discharged_at",
                "visit_reason_hms": "visit_reason_hms",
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

    def _cols(self) -> tuple[Dict[str, str], Dict[str, str], str, str]:
        pc = {k: _safe_ident(v) for k, v in self.mapping["patient_columns"].items()}
        ec = {k: _safe_ident(v) for k, v in self.mapping["encounter_columns"].items()}
        p_tbl = _safe_ident(self.mapping["source"]["patients_view"])
        e_tbl = _safe_ident(self.mapping["source"]["encounters_view"])
        return pc, ec, p_tbl, e_tbl

    def _select_projection(self) -> str:
        pc, ec, p_tbl, e_tbl = self._cols()
        e_pid = ec.get("patient_id", pc["patient_id"])
        return f"""
            SELECT
                p.{pc['patient_id']} AS patient_id,
                p.{pc['full_name']} AS full_name,
                p.{pc['age_display']} AS age_display,
                p.{pc['sex']} AS sex,
                p.{pc['dob']} AS dob,
                p.{pc['blood_group']} AS blood_group,
                p.{pc['campus']} AS campus,
                p.{pc['phone_masked']} AS phone_masked,
                p.{pc['known_allergies_hms']} AS known_allergies_hms,
                p.{pc['abha_address']} AS abha_address,
                e.{ec['encounter_id']} AS encounter_id,
                e.{ec['department']} AS department,
                e.{ec['ward']} AS ward,
                e.{ec['room_category']} AS room_category,
                e.{ec['bed']} AS bed,
                e.{ec['assigned_doctor']} AS assigned_doctor,
                e.{ec['admission_status']} AS admission_status,
                e.{ec['admitted_at']} AS admitted_at,
                e.{ec['discharged_at']} AS discharged_at,
                e.{ec['visit_reason_hms']} AS visit_reason_hms,
                e.{ec['icd10_code']} AS icd10_code
            FROM {p_tbl} p
            JOIN {e_tbl} e ON e.{e_pid} = p.{pc['patient_id']}
        """

    def list_patients(
        self,
        *,
        status: Optional[str] = None,
        campus: Optional[str] = None,
        query: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        pc, ec, _, _ = self._cols()
        sql = self._select_projection() + " WHERE 1=1"
        params: List[Any] = []
        if status and status.lower() != "all":
            sql += f" AND LOWER(e.{ec['admission_status']}) = LOWER(?)"
            params.append(status)
        if campus and campus.lower() != "all":
            sql += f" AND LOWER(p.{pc['campus']}) = LOWER(?)"
            params.append(campus)
        if query and query.strip():
            q = f"%{query.strip()}%"
            sql += f""" AND (
                p.{pc['patient_id']} LIKE ? OR
                p.{pc['full_name']} LIKE ? OR
                e.{ec['department']} LIKE ? OR
                e.{ec['assigned_doctor']} LIKE ? OR
                e.{ec['bed']} LIKE ? OR
                e.{ec['room_category']} LIKE ? OR
                e.{ec['icd10_code']} LIKE ?
            )"""
            params.extend([q, q, q, q, q, q, q])
        sql += f"""
            ORDER BY
                CASE e.{ec['admission_status']}
                    WHEN 'Admitted' THEN 0
                    WHEN 'OP Consultation' THEN 1
                    ELSE 2
                END,
                p.{pc['patient_id']} ASC
        """
        conn = self._connect_ro()
        try:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]
        finally:
            conn.close()

    def get_patient(self, patient_id: str) -> Optional[Dict[str, Any]]:
        pc, _, _, _ = self._cols()
        conn = self._connect_ro()
        try:
            row = conn.execute(
                self._select_projection() + f" WHERE p.{pc['patient_id']} = ?",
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
        pc, _, p_tbl, _ = self._cols()
        conn = self._connect_ro()
        try:
            q_only = int(conn.execute("PRAGMA query_only;").fetchone()[0])
            write_blocked = False
            error_msg = ""
            try:
                conn.execute(
                    f"UPDATE {p_tbl} SET {pc['full_name']} = 'MUTATION_TEST' WHERE 1=0"
                )
            except sqlite3.OperationalError as exc:
                write_blocked = True
                error_msg = str(exc)
            patient_count = int(conn.execute(f"SELECT COUNT(*) FROM {p_tbl}").fetchone()[0])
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
