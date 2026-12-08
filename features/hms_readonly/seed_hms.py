"""Seed temporary fixture representing Dr. Mehta's Hospitals' existing HMS database.

In production, Hospital Companion never creates or writes to the HMS database; it connects
to an IT-approved read-only database view. This module creates the local fixture once so
the application can be evaluated end-to-end with temporary hospital data.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import List, Tuple


HMS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS hms_patients (
    patient_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    age_display TEXT NOT NULL,
    sex TEXT NOT NULL,
    dob TEXT NOT NULL,
    blood_group TEXT NOT NULL,
    campus TEXT NOT NULL,
    phone_masked TEXT NOT NULL,
    known_allergies_hms TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hms_encounters (
    encounter_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES hms_patients(patient_id),
    department TEXT NOT NULL,
    ward TEXT NOT NULL,
    bed TEXT NOT NULL,
    assigned_doctor TEXT NOT NULL,
    admission_status TEXT NOT NULL,
    admitted_at TEXT NOT NULL,
    discharged_at TEXT,
    visit_reason_hms TEXT NOT NULL
);
"""


HMS_PATIENTS_SEED: List[Tuple] = [
    (
        "MH-014825",
        "Aarav Subramanian",
        "7 yrs",
        "Male",
        "2018-08-14",
        "O+",
        "Chetpet",
        "+91 98401 •••42",
        "Ibuprofen (mild GI intolerance)",
    ),
    (
        "MH-014902",
        "Lakshmi Narayanan",
        "62 yrs",
        "Female",
        "1964-02-09",
        "B+",
        "Chetpet",
        "+91 94442 •••18",
        "Sulfonamides (rash)",
    ),
    (
        "MH-014940",
        "Kavya Raghavan",
        "29 yrs",
        "Female",
        "1996-11-23",
        "A+",
        "Chetpet",
        "+91 98845 •••71",
        "No known drug allergies",
    ),
    (
        "MH-014788",
        "Baby of Divya Karthik",
        "14 days",
        "Male",
        "2026-03-29",
        "O+",
        "Velappanchavadi",
        "+91 97909 •••63",
        "No known drug allergies",
    ),
    (
        "MH-014611",
        "Sundararajan V.",
        "54 yrs",
        "Male",
        "1971-07-04",
        "AB+",
        "Chetpet",
        "+91 98410 •••05",
        "Tramadol (nausea)",
    ),
    (
        "MH-015004",
        "Ananya Krishnan",
        "4 yrs",
        "Female",
        "2021-12-19",
        "B+",
        "Velappanchavadi",
        "+91 99620 •••89",
        "House dust mites (environmental)",
    ),
]


HMS_ENCOUNTERS_SEED: List[Tuple] = [
    (
        "ENC-2026-8841",
        "MH-014825",
        "Pediatric",
        "Pediatric Ward B",
        "B-12",
        "Dr. Kumar",
        "Admitted",
        "2026-04-12T08:30:00",
        None,
        "Acute febrile illness with lower respiratory tract symptoms",
    ),
    (
        "ENC-2026-8859",
        "MH-014902",
        "Cardiology",
        "Cardiology Step-Down",
        "C-04",
        "Dr. Meenakshi Sundaram",
        "Admitted",
        "2026-04-12T09:15:00",
        None,
        "Blood pressure optimisation & exertional dyspnoea evaluation",
    ),
    (
        "ENC-2026-8872",
        "MH-014940",
        "Obstetrics & Gynecology",
        "Maternity Ward M",
        "M-08",
        "Dr. Priya Venkatesh",
        "Admitted",
        "2026-04-12T10:40:00",
        None,
        "36-week antenatal inpatient fetal monitoring",
    ),
    (
        "ENC-2026-8790",
        "MH-014788",
        "Neonatology (NICU)",
        "Level-III NICU",
        "N-03",
        "Dr. Senthil Nathan",
        "Admitted",
        "2026-04-10T18:10:00",
        None,
        "Neonatal unconjugated hyperbilirubinaemia post phototherapy",
    ),
    (
        "ENC-2026-8615",
        "MH-014611",
        "Orthopedics",
        "Ortho Inpatient Unit",
        "OR-06",
        "Dr. Arvind Rajagopal",
        "Discharged",
        "2026-04-07T14:00:00",
        "2026-04-10T15:30:00",
        "Right tibial shaft fracture — interlocking nailing follow-up",
    ),
    (
        "ENC-2026-8903",
        "MH-015004",
        "Pediatric OP",
        "Outpatient Block 2",
        "OP-04",
        "Dr. Kumar",
        "OP Consultation",
        "2026-04-12T13:00:00",
        None,
        "Episodic wheeze review & spacer technique check",
    ),
]


def ensure_hms_seeded(hms_db_path: Path) -> Path:
    hms_db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(hms_db_path))
    try:
        conn.executescript(HMS_SCHEMA_SQL)
        cur = conn.execute("SELECT COUNT(*) FROM hms_patients")
        if cur.fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO hms_patients VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                HMS_PATIENTS_SEED,
            )
            conn.executemany(
                "INSERT INTO hms_encounters VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                HMS_ENCOUNTERS_SEED,
            )
            conn.commit()
    finally:
        conn.close()
    return hms_db_path
