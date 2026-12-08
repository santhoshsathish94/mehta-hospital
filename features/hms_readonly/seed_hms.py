"""Temporary HMS database fixture grounded in Dr. Mehta's Hospitals' verified public structure.

Uses actual campuses (`Chetpet` Central Campus & `Velappanchavadi` Global Campus),
actual published inpatient room/ICU categories (`General Ward`, `Semi-Private`,
`Private AC Room`, `Deluxe AC Room`, `PICU`, `47-Bed Level-III NICU`), actual
published consultant doctors from `mehtahospital.com`, and standard `ICD-10` / `ABHA` fields.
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
    known_allergies_hms TEXT NOT NULL,
    abha_address TEXT
);

CREATE TABLE IF NOT EXISTS hms_encounters (
    encounter_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES hms_patients(patient_id),
    department TEXT NOT NULL,
    ward TEXT NOT NULL,
    room_category TEXT NOT NULL,
    bed TEXT NOT NULL,
    assigned_doctor TEXT NOT NULL,
    admission_status TEXT NOT NULL,
    admitted_at TEXT NOT NULL,
    discharged_at TEXT,
    visit_reason_hms TEXT NOT NULL,
    icd10_code TEXT NOT NULL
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
        "Ibuprofen (mild GI intolerance — SNOMED 293619005)",
        "aarav.subramanian@abdm",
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
        "Sulfonamides (cutaneous rash — SNOMED 91939003)",
        "lakshmi.narayanan64@abdm",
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
        "kavya.raghavan@abdm",
    ),
    (
        "MH-014788",
        "Baby of Divya Karthik",
        "14 days",
        "Male",
        "2026-03-29",
        "O+",
        "Chetpet",
        "+91 97909 •••63",
        "No known drug allergies",
        None,
    ),
    (
        "MH-015018",
        "Arjun Venkatesan",
        "9 yrs",
        "Male",
        "2016-10-05",
        "A1+",
        "Chetpet",
        "+91 98407 •••31",
        "Avoid NSAIDs (thrombocytopenia precaution)",
        "arjun.v2016@abdm",
    ),
    (
        "MH-015027",
        "Gopalakrishnan R.",
        "58 yrs",
        "Male",
        "1967-05-18",
        "O+",
        "Velappanchavadi",
        "+91 94450 •••92",
        "No known drug allergies",
        "gopalakrishnan.r@abdm",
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
        "sundararajan.v@abdm",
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
        "House dust mites (environmental trigger)",
        None,
    ),
]


HMS_ENCOUNTERS_SEED: List[Tuple] = [
    (
        "ENC-2026-8841",
        "MH-014825",
        "Pediatric",
        "Pediatric Inpatient Block B",
        "Semi-Private (Twin Sharing)",
        "B-12",
        "Dr. Premkumar L K (Dr. Kumar)",
        "Admitted",
        "2026-04-12T08:30:00",
        None,
        "Acute febrile lower respiratory tract illness — IV hydration & monitoring",
        "J20.9",
    ),
    (
        "ENC-2026-8859",
        "MH-014902",
        "Cardiology",
        "Cardiac Step-Down Unit",
        "Private AC Room",
        "C-04",
        "Dr. Naveen Raja R",
        "Admitted",
        "2026-04-12T09:15:00",
        None,
        "Hypertensive heart evaluation & exertional dyspnoea workup",
        "I10",
    ),
    (
        "ENC-2026-8872",
        "MH-014940",
        "Obstetrics & Gynecology",
        "Savitha Ben Maternity Wing",
        "Deluxe AC Room",
        "M-08",
        "Dr. Premalatha R",
        "Admitted",
        "2026-04-12T10:40:00",
        None,
        "36-week third-trimester antenatal fetal surveillance",
        "Z34.83",
    ),
    (
        "ENC-2026-8801",
        "MH-014788",
        "Neonatology (NICU)",
        "47-Bed Level-III NICU",
        "Level-III NICU (47 Beds)",
        "N-03",
        "Dr. Lakshmi V",
        "Admitted",
        "2026-04-10T18:10:00",
        None,
        "Neonatal unconjugated hyperbilirubinaemia post LED phototherapy",
        "P59.9",
    ),
    (
        "ENC-2026-8911",
        "MH-015018",
        "PICU",
        "Pediatric Intensive Care Unit",
        "Pediatric Intensive Care Unit (PICU)",
        "PICU-02",
        "Dr. Sasidaran K",
        "Admitted",
        "2026-04-12T13:50:00",
        None,
        "Pediatric dengue with warning signs — serial PCV & fluid titration",
        "A97.1",
    ),
    (
        "ENC-2026-8924",
        "MH-015027",
        "Internal Medicine & Diabetology",
        "Global Campus Medical Wing",
        "Private AC Room",
        "V-14",
        "Dr. Rose Raichel M",
        "Admitted",
        "2026-04-12T08:15:00",
        None,
        "Type 2 diabetes glycemic optimisation & blood pressure review",
        "E11.65",
    ),
    (
        "ENC-2026-8615",
        "MH-014611",
        "Orthopedics",
        "Orthopedics & Trauma Ward",
        "General Ward",
        "OR-06",
        "Dr. Navin Balasubramanian",
        "Discharged",
        "2026-04-07T14:00:00",
        "2026-04-10T15:30:00",
        "Closed interlocking nailing of right tibial shaft fracture",
        "S82.201A",
    ),
    (
        "ENC-2026-8903",
        "MH-015004",
        "Pediatrics",
        "Global Campus Pediatric OPD",
        "OP Consultation",
        "OP-04",
        "Dr. Manoj Kumar D",
        "OP Consultation",
        "2026-04-12T13:00:00",
        None,
        "Episodic viral/dust-triggered wheeze & valved spacer review",
        "J45.20",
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
                "INSERT INTO hms_patients VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                HMS_PATIENTS_SEED,
            )
            conn.executemany(
                "INSERT INTO hms_encounters VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                HMS_ENCOUNTERS_SEED,
            )
            conn.commit()
    finally:
        conn.close()
    return hms_db_path
