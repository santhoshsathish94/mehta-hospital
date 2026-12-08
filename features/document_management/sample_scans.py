"""Generate realistic scanned hospital document sheets (SVG + PNG) for Mehta Hospital Companion.

Preserves crisp clinical typography, handwriting-style assessment entries, tabular lab values,
and bounding-box coordinates (`x`, `y`, `w`, `h` in % of page) so every AI-extracted fact
jumps directly to its exact highlighted region on the original page.
"""
from __future__ import annotations

import base64
import hashlib
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Tuple

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except Exception:
    HAS_PIL = False


SCAN_SPECS: List[Dict] = [
    {
        "doc_id": "DOC-MH014825-01",
        "patient_id": "MH-014825",
        "title": "Pediatric Initial Assessment & Triage Sheet",
        "doc_type": "Initial Assessment",
        "page_count": 2,
        "captured_by": "Staff Nurse Revathi S.",
        "captured_at": "2026-04-12T08:42:00",
        "association_confidence": 0.98,
        "needs_association_review": False,
        "handwritten": True,
        "header_dept": "DR. MEHTA'S HOSPITALS · CHETPET · PEDIATRIC INPATIENT UNIT",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | 7y Male | Semi-Private Bed: B-12 | Dr. Premkumar L K (Dr. Kumar)",
        "sections": [
            ("NABH AAC.4 Chief Complaint & Presenting History (Handwritten Triage)", [
                "3-day high-grade intermittent fever (peak 39.2 C at home) with wet cough & reduced oral intake.",
                "No history of seizures, lethargy, or rash today. PEWS Score: 2 (Low-Moderate). Fall-Risk: Low.",
            ], (6, 22, 88, 15)),
            ("LOINC 85353-1 Admission Vital Signs & Anthropometry (08:30 AM)", [
                "Temperature: 38.9 °C (LOINC 8310-5) |   Heart Rate: 112 bpm (LOINC 8867-4)",
                "SpO2: 97 % on Room Air (59408-5)    |   Resp. Rate: 26 /min (LOINC 9279-1)",
                "Weight: 22.4 kg (LOINC 29463-7)     |   BP: 98/64 mmHg (LOINC 85354-9)",
            ], (6, 41, 88, 18)),
            ("SNOMED CT Allergies & Prior Sensitivities", [
                "Documented mild GI intolerance to Ibuprofen (prefer Paracetamol for antipyretics).",
                "No known beta-lactam anaphylaxis.",
            ], (6, 63, 88, 14)),
            ("Initial Clinical Assessment Plan (Dr. Premkumar L K — Signed within NABH Timeline)", [
                "ICD-10 J20.9: Admit to Bed B-12 for IV hydration, antipyretics, NABL CBC+CRP & CXR PA.",
            ], (6, 80, 88, 12)),
        ],
        "page2_sections": [
            ("4-Hourly Pediatric Nursing Observation Chart — Page 2", [
                "08:30  |  Temp 38.9 °C  |  HR 112 bpm  |  RR 26/min  |  SpO2 97% RA  |  Oral sips tolerated",
                "12:30  |  Temp 38.1 °C  |  HR 104 bpm  |  RR 24/min  |  SpO2 98% RA  |  Post Paracetamol 7 mL",
                "16:30  |  Temp 37.6 °C  |  HR 98 bpm   |  RR 22/min  |  SpO2 99% RA  |  Playful, good urine output",
            ], (6, 24, 88, 30)),
            ("Intake / Output Balance Summary", [
                "IV DNS @ 45 mL/hr + Oral ORS 320 mL  |  Urine output: 380 mL / 8 hrs (2.1 mL/kg/hr).",
            ], (6, 59, 88, 15)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-02",
        "patient_id": "MH-014825",
        "title": "Hematology & Acute Phase Panel (CBC + CRP)",
        "doc_type": "Laboratory Report",
        "page_count": 1,
        "captured_by": "Lab Interface Scan · MRD",
        "captured_at": "2026-04-12T10:18:00",
        "association_confidence": 0.99,
        "needs_association_review": False,
        "handwritten": False,
        "header_dept": "DR. MEHTA'S DEPARTMENT OF PATHOLOGY & LABORATORY MEDICINE (NABL)",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | 7y Male | Specimen: EDTA + Serum #LAB-88412",
        "sections": [
            ("Complete Blood Count (Automated Cell Counter)", [
                "Hemoglobin (Hb)        : 11.8 g/dL        (Ref: 11.5 – 15.5 g/dL)",
                "Total WBC Count        : 14,200 /µL  [H]  (Ref: 4,500 – 11,000 /µL)",
                "Neutrophils / Lymphs   : 74 % / 20 %",
                "Platelet Count         : 245,000 /µL      (Ref: 150,000 – 400,000 /µL)",
            ], (6, 23, 88, 25)),
            ("Inflammatory Biochemistry", [
                "C-Reactive Protein (CRP): 38.4 mg/L  [H]  (Ref: < 5.0 mg/L — Nephelometry)",
            ], (6, 53, 88, 14)),
            ("NABL ISO 15189 Pathologist Verification", [
                "Verified by Dr. Lydia Jeris W, Consultant Pathologist · ABDM DiagnosticReportRecord archived.",
            ], (6, 72, 88, 12)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-03",
        "patient_id": "MH-014825",
        "title": "Inpatient Pediatric Medication & Nebulisation Chart",
        "doc_type": "Prescription",
        "page_count": 1,
        "captured_by": "Ward Pharmacist / Nurse Scan",
        "captured_at": "2026-04-12T10:45:00",
        "association_confidence": 0.97,
        "needs_association_review": False,
        "handwritten": True,
        "header_dept": "DR. MEHTA'S HOSPITALS · INPATIENT MEDICATION ORDER SHEET",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | Weight: 22.4 kg | Prescriber: Dr. Kumar (Reg #TN-44821)",
        "sections": [
            ("Active Scheduled & PRN Medications", [
                "1. Inj. Ceftriaxone 1 g IV OD (slow infusion over 30 min) — Day 1 started 11:00 AM",
                "2. Syp. Paracetamol (250 mg / 5 mL) — 7 mL PO q6h PRN Temp >= 38.0 °C",
                "3. Nebulisation Salbutamol 2.5 mg in 3 mL NS q8h — monitor HR & auscultation",
                "4. Oral Rehydration Solution (WHO ORS) ad lib + Tab. Zinc Sulfate 20 mg PO OD",
            ], (6, 24, 88, 30)),
            ("Allergy Safety Box (Handwritten Highlight)", [
                "AVOID NSAIDs / Ibuprofen (prior gastric upset noted on triage form).",
            ], (6, 59, 88, 14)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-04",
        "patient_id": "MH-014825",
        "title": "Chest Radiograph (PA View) — Investigation Report",
        "doc_type": "Investigation Report",
        "page_count": 1,
        "captured_by": "Radiology Desk Scan",
        "captured_at": "2026-04-12T11:30:00",
        "association_confidence": 0.99,
        "needs_association_review": False,
        "handwritten": False,
        "header_dept": "DR. MEHTA'S IMAGING & RADIOLOGY SERVICES · CHETPET",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | 7y Male | Study: Digital CXR PA (#RAD-3091)",
        "sections": [
            ("Radiological Findings", [
                "Mild bilateral perihilar bronchial wall thickening noted.",
                "Both costophrenic angles are clear; no focal lobar consolidation or pleural effusion.",
                "Cardiac silhouette normal in size (CTR 0.46).",
            ], (6, 25, 88, 24)),
            ("DICOM DX Radiologist Summary", [
                "Reported by Dr. Ajith Shankar P S, Consultant Radiology & Imaging Sciences · Study #RAD-3091.",
            ], (6, 55, 88, 13)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-05",
        "patient_id": "MH-014825",
        "title": "Evening Pediatric Ward Round Progress Note",
        "doc_type": "Doctor's Note",
        "page_count": 1,
        "captured_by": "Staff Nurse Revathi S.",
        "captured_at": "2026-04-12T17:10:00",
        "association_confidence": 0.96,
        "needs_association_review": False,
        "handwritten": True,
        "header_dept": "DR. MEHTA'S HOSPITALS · CLINICAL PROGRESS RECORD",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | Bed: B-12 | Consultant: Dr. Kumar",
        "sections": [
            ("17:00 Ward Round Observations (Handwritten)", [
                "Fever settling (37.6 °C at 16:30); child comfortable, accepting soft idli & fluids.",
                "Chest auscultation: scattered bilateral conducted sounds, good air entry bilaterally, SpO2 99% RA.",
                "Plan: Continue current IV antibiotic + nebulisation overnight; repeat CRP tomorrow morning.",
            ], (6, 25, 88, 30)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-06",
        "patient_id": "MH-014825",
        "title": "Prior OP Visit Note — Seasonal Viral Bronchitis (Nov 2025)",
        "doc_type": "Doctor's Note",
        "page_count": 1,
        "captured_by": "MRD Historical Archive Scan",
        "captured_at": "2025-11-18T11:20:00",
        "association_confidence": 0.95,
        "needs_association_review": False,
        "handwritten": True,
        "header_dept": "DR. MEHTA'S HOSPITALS · OUTPATIENT PEDIATRIC RECORD",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | OP Visit: 18-Nov-2025 | Dr. Kumar",
        "sections": [
            ("Historical OP Summary", [
                "Presented with mild wheeze during northeast monsoon; responded promptly to 3-day Levosalbutamol.",
                "Weight in Nov 2025: 21.6 kg (healthy growth velocity to 22.4 kg in Apr 2026).",
            ], (6, 26, 88, 24)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-07",
        "patient_id": "MH-014825",
        "title": "Immunisation & Growth Percentile Card Copy",
        "doc_type": "Initial Assessment",
        "page_count": 1,
        "captured_by": "MRD Intake Desk",
        "captured_at": "2026-04-12T09:05:00",
        "association_confidence": 0.98,
        "needs_association_review": False,
        "handwritten": False,
        "header_dept": "DR. MEHTA'S CHILD HEALTH & IMMUNISATION RECORD",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | DOB: 14-Aug-2018",
        "sections": [
            ("Recorded Immunisations", [
                "BCG, OPV/IPV, Pentavalent x3, MMR x2, PCV Booster, Typhoid Conjugate, DPT 5y Booster: COMPLETE.",
                "IAP Growth Chart: Weight 55th percentile (22.4 kg), Height 58th percentile (121 cm).",
            ], (6, 26, 88, 24)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-08",
        "patient_id": "MH-014825",
        "title": "Blood Culture Preliminary 12-Hour Aerobic Status",
        "doc_type": "Laboratory Report",
        "page_count": 1,
        "captured_by": "Microbiology Lab Scan",
        "captured_at": "2026-04-12T20:05:00",
        "association_confidence": 0.99,
        "needs_association_review": False,
        "handwritten": False,
        "header_dept": "DR. MEHTA'S MICROBIOLOGY LABORATORY · BACTEC AUTOMATED SYSTEM",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | Sample: Peripheral Blood Culture #MIC-1194",
        "sections": [
            ("Interim NABL Culture Status (LOINC 600-7)", [
                "12-hour BACTEC aerobic bottle incubation: NO GROWTH SO FAR — Reviewed by Dr. Pushkala Subramanian (Microbiology).",
            ], (6, 28, 88, 20)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-09",
        "patient_id": "MH-014825",
        "title": "Urine Routine & Microscopy Report",
        "doc_type": "Laboratory Report",
        "page_count": 1,
        "captured_by": "Pathology Desk Scan",
        "captured_at": "2026-04-12T12:10:00",
        "association_confidence": 0.98,
        "needs_association_review": False,
        "handwritten": False,
        "header_dept": "DR. MEHTA'S CLINICAL PATHOLOGY",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | Midstream Urine #URN-4402",
        "sections": [
            ("Urinalysis Table", [
                "Appearance: Clear pale yellow  |  Specific Gravity: 1.015  |  Protein/Glucose: Nil",
                "Pus cells: 1–2 /hpf  |  RBC: Nil  |  Nitrite / Leukocyte Esterase: Negative",
            ], (6, 27, 88, 22)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-10",
        "patient_id": "MH-014825",
        "title": "Nebulisation & Respiratory Therapy Administration Log",
        "doc_type": "Initial Assessment",
        "page_count": 1,
        "captured_by": "Respiratory Therapist K. Manoj",
        "captured_at": "2026-04-12T16:50:00",
        "association_confidence": 0.96,
        "needs_association_review": False,
        "handwritten": True,
        "header_dept": "DR. MEHTA'S PEDIATRIC RESPIRATORY CARE SHEET",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | Bed: B-12",
        "sections": [
            ("Nebulisation Sessions", [
                "09:15 AM & 05:15 PM: Salbutamol 2.5 mg given via pediatric mask; pre-SpO2 97% -> post-SpO2 99%.",
            ], (6, 28, 88, 20)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-11",
        "patient_id": "MH-014825",
        "title": "Prior Discharge Summary — Acute Gastroenteritis (Aug 2023)",
        "doc_type": "Discharge Summary",
        "page_count": 1,
        "captured_by": "MRD Historical Archive Scan",
        "captured_at": "2023-08-09T14:00:00",
        "association_confidence": 0.97,
        "needs_association_review": False,
        "handwritten": False,
        "header_dept": "DR. MEHTA'S HOSPITALS · HISTORICAL DISCHARGE SUMMARY",
        "patient_banner": "UHID: MH-014825 | Aarav Subramanian | Admission: 07–09 Aug 2023 | Dr. Kumar",
        "sections": [
            ("Summary of Past Admission", [
                "2-day stay for viral gastroenteritis with mild dehydration; discharged well on ORS & probiotics.",
                "Gastric irritation after single outside dose of Ibuprofen documented during 2023 admission.",
            ], (6, 27, 88, 22)),
        ],
    },
    {
        "doc_id": "DOC-MH014825-12",
        "patient_id": "MH-014825",
        "title": "Unmatched Paper Lab Slip — HbA1c & Fasting Lipid Panel (UHID MH-014902 Printed on Header)",
        "doc_type": "Laboratory Report",
        "page_count": 1,
        "captured_by": "Batch Tray Scanner #2",
        "captured_at": "2026-04-12T17:42:00",
        "association_confidence": 0.31,
        "needs_association_review": True,
        "suggested_patient_id": "MH-014902",
        "handwritten": False,
        "header_dept": "DR. MEHTA'S BIOCHEMISTRY LAB · BATCH SCANNER ALERT: HEADER UHID MISMATCH",
        "patient_banner": "PRINTED SLIP HEADER: UHID MH-014902 | Lakshmi Narayanan | 62y Female | Cardiology Bed C-04",
        "sections": [
            ("Biochemistry Values on Scanned Slip", [
                "HbA1c (HPLC)           : 7.6 %    [H]   (Target < 7.0 %)",
                "LDL Cholesterol        : 118 mg/dL      |   Triglycerides: 162 mg/dL",
            ], (6, 26, 88, 22)),
            ("Companion Association Flag", [
                "Scanned inside MH-014825 batch folder, but slip text identifies UHID MH-014902 (Lakshmi Narayanan).",
                "Held out of Aarav Subramanian's verified summary — awaiting 1-click staff re-link to MH-014902.",
            ], (6, 54, 88, 18)),
        ],
    },
    # Other 5 hospital patients
    {
        "doc_id": "DOC-MH014902-01",
        "patient_id": "MH-014902",
        "title": "2D Echocardiography & 12-Lead ECG Investigation Report",
        "doc_type": "Investigation Report",
        "page_count": 1,
        "captured_by": "Cardiology Lab Tech",
        "captured_at": "2026-04-12T09:50:00",
        "association_confidence": 0.99,
        "needs_association_review": False,
        "handwritten": False,
        "header_dept": "DR. MEHTA'S HEART & VASCULAR CENTRE · CHETPET",
        "patient_banner": "UHID: MH-014902 | Lakshmi Narayanan | 62y Female | Private AC Bed: C-04 | Dr. Naveen Raja R",
        "sections": [
            ("2D Echo & Doppler Findings", [
                "LV Ejection Fraction (LVEF): 54 %  |  Concentric Grade I LV diastolic dysfunction.",
                "No regional wall motion abnormality; valves structurally normal; no pericardial effusion.",
            ], (6, 25, 88, 22)),
            ("12-Lead Resting ECG & Cardiac Biomarker", [
                "Normal Sinus Rhythm at 76 bpm; no acute ST-T elevation. High-sensitivity Troponin-I: 8 ng/L (Normal < 14).",
            ], (6, 52, 88, 18)),
        ],
    },
    {
        "doc_id": "DOC-MH014902-02",
        "patient_id": "MH-014902",
        "title": "Cardiology & Diabetology Inpatient Medication Chart",
        "doc_type": "Prescription",
        "page_count": 1,
        "captured_by": "Cardiology Ward Nurse",
        "captured_at": "2026-04-12T10:30:00",
        "association_confidence": 0.98,
        "needs_association_review": False,
        "handwritten": True,
        "header_dept": "DR. MEHTA'S CARDIOLOGY STEP-DOWN · MEDICATION SHEET",
        "patient_banner": "UHID: MH-014902 | Lakshmi Narayanan | 62y Female | Allergy: Sulfonamides",
        "sections": [
            ("Current Inpatient Regimen", [
                "1. Tab. Telmisartan 40 mg PO OD (BP today 136/82 mmHg)",
                "2. Tab. Rosuvastatin 20 mg + Aspirin 75 mg PO HS",
                "3. Tab. Metformin SR 500 mg BD + Empagliflozin 10 mg OD",
            ], (6, 26, 88, 26)),
        ],
    },
    {
        "doc_id": "DOC-MH014940-01",
        "patient_id": "MH-014940",
        "title": "36-Week Antenatal Assessment & Non-Stress Test (NST)",
        "doc_type": "Investigation Report",
        "page_count": 1,
        "captured_by": "Maternity Nurse Anitha P.",
        "captured_at": "2026-04-12T11:15:00",
        "association_confidence": 0.99,
        "needs_association_review": False,
        "handwritten": True,
        "header_dept": "DR. MEHTA'S MATERNITY & OBGY CENTRE · CHETPET",
        "patient_banner": "UHID: MH-014940 | Kavya Raghavan | 29y Female | G2P1L1 @ 36w+2d | Deluxe AC Bed: M-08 | Dr. Premalatha R",
        "sections": [
            ("Maternal & Fetal Observations", [
                "Maternal BP: 116/74 mmHg  |  Hemoglobin: 11.4 g/dL  |  Fasting/2h OGTT: 86 / 128 mg/dL (Normal).",
                "Fetal NST (20 min): REACTIVE — baseline FHR 142 bpm with 3 accelerations >15 bpm x 15s, no decelerations.",
            ], (6, 26, 88, 26)),
        ],
    },
    {
        "doc_id": "DOC-MH014788-01",
        "patient_id": "MH-014788",
        "title": "NICU Neonatal Bilirubin & Phototherapy Chart",
        "doc_type": "Laboratory Report",
        "page_count": 1,
        "captured_by": "NICU Charge Nurse Deepa M.",
        "captured_at": "2026-04-12T07:45:00",
        "association_confidence": 0.99,
        "needs_association_review": False,
        "handwritten": True,
        "header_dept": "DR. MEHTA'S 47-BED LEVEL-III NICU · CHETPET CENTRAL CAMPUS",
        "patient_banner": "UHID: MH-014788 | Baby of Divya Karthik | 14d Male | Warmer: N-03 | Dr. Lakshmi V",
        "sections": [
            ("Serial Bilirubin & Feeding Trend", [
                "Total Serum Bilirubin: 13.8 mg/dL (down from 17.4 mg/dL pre-LED phototherapy; Direct: 0.5 mg/dL).",
                "Current Weight: 3.12 kg (+35 g/day on exclusive expressed breast milk); SpO2 99%, active cry.",
            ], (6, 26, 88, 26)),
        ],
    },
    {
        "doc_id": "DOC-MH014611-01",
        "patient_id": "MH-014611",
        "title": "Orthopedics Post-Operative Discharge Summary (Right Tibial ORIF)",
        "doc_type": "Discharge Summary",
        "page_count": 1,
        "captured_by": "Orthopedics Discharge Desk",
        "captured_at": "2026-04-10T15:30:00",
        "association_confidence": 0.99,
        "needs_association_review": False,
        "handwritten": False,
        "header_dept": "DR. MEHTA'S ORTHOPEDICS & TRAUMA UNIT · CHETPET",
        "patient_banner": "UHID: MH-014611 | Sundararajan V. | 54y Male | Status: Discharged | Dr. Navin Balasubramanian",
        "sections": [
            ("NABH AAC.14 Standardized Operative & Discharge Summary (ICD-10 S82.201A)", [
                "Closed interlocking intramedullary nailing of right tibial shaft fracture performed uneventfully.",
                "Post-op Check X-Ray: satisfactory anatomical alignment & hardware position; wound clean & dry.",
                "Advice: Non-weight-bearing walker x 4 weeks; Suture review 20-Apr-2026. Emergency: 044 4005 4005.",
            ], (6, 25, 88, 28)),
        ],
    },
    {
        "doc_id": "DOC-MH015004-01",
        "patient_id": "MH-015004",
        "title": "Pediatric OP Wheeze Assessment & Spacer Prescription",
        "doc_type": "Prescription",
        "page_count": 1,
        "captured_by": "Velappanchavadi OP Desk",
        "captured_at": "2026-04-12T13:15:00",
        "association_confidence": 0.98,
        "needs_association_review": False,
        "handwritten": True,
        "header_dept": "DR. MEHTA'S HOSPITALS · VELAPPANCHAVADI · PEDIATRIC OP",
        "patient_banner": "UHID: MH-015004 | Ananya Krishnan | 4y Female | OP Consultation | Dr. Manoj Kumar D",
        "sections": [
            ("ABDM OPConsultRecord & PrescriptionRecord (ICD-10 J45.20)", [
                "Afebrile (37.0 °C), mild expiratory wheeze after dust exposure, SpO2 98% RA, Weight 15.8 kg.",
                "Rx: MDI Levosalbutamol 50 mcg — 2 puffs via pediatric valved spacer + mask q6h x 3 days.",
                "Known Trigger / Sensitivity: House dust mites. Velappanchavadi Emergency: 044 4047 4047.",
            ], (6, 25, 88, 28)),
        ],
    },
    {
        "doc_id": "DOC-MH015018-01",
        "patient_id": "MH-015018",
        "title": "PICU Hourly Hemodynamic, Hematocrit & Fluid Balance Sheet",
        "doc_type": "Initial Assessment",
        "page_count": 1,
        "captured_by": "PICU Charge Nurse Kavitha M.",
        "captured_at": "2026-04-12T14:20:00",
        "association_confidence": 0.99,
        "needs_association_review": False,
        "handwritten": True,
        "header_dept": "DR. MEHTA'S PEDIATRIC INTENSIVE CARE UNIT (PICU) · CHETPET",
        "patient_banner": "UHID: MH-015018 | Arjun Venkatesan | 9y Male | Bed: PICU-02 | Dr. Sasidaran K",
        "sections": [
            ("PICU Critical Monitoring (LOINC 85353-1 + PEWS)", [
                "Temperature: 37.8 °C  |  Heart Rate: 96 bpm  |  SpO2: 99 % RA  |  BP: 104/68 mmHg (Warm peripheries)",
                "Platelet Count: 92,000 /µL (rising from 78,000 /µL)  |  Packed Cell Volume (PCV): 38.5 % (stable).",
                "Weight: 28.0 kg  |  Strict isotonic fluid titration @ 3 mL/kg/hr; urine output 1.8 mL/kg/hr.",
            ], (6, 25, 88, 28)),
        ],
    },
    {
        "doc_id": "DOC-MH015027-01",
        "patient_id": "MH-015027",
        "title": "Internal Medicine & Diabetology Glycemic & Renal Panel",
        "doc_type": "Laboratory Report",
        "page_count": 1,
        "captured_by": "Velappanchavadi NABL Lab",
        "captured_at": "2026-04-12T08:55:00",
        "association_confidence": 0.99,
        "needs_association_review": False,
        "handwritten": False,
        "header_dept": "DR. MEHTA'S GLOBAL CAMPUS · VELAPPANCHAVADI · NABL BIOCHEMISTRY",
        "patient_banner": "UHID: MH-015027 | Gopalakrishnan R. | 58y Male | Private AC Bed: V-14 | Dr. Rose Raichel M",
        "sections": [
            ("NABL Glycemic & Metabolic Profile (Verified by Dr. Lydia Jeris W)", [
                "HbA1c (HPLC)           : 8.4 %    [H]   (LOINC 4548-4 · Ref < 7.0 %)",
                "Hemoglobin (Hb)        : 13.4 g/dL      (LOINC 718-7)  |  NEWS2 Score: 1",
                "Seated Blood Pressure  : 132/80 mmHg    (LOINC 85354-9)",
            ], (6, 25, 88, 26)),
        ],
    },
]


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _logo_data_uri() -> str:
    logo_path = Path(__file__).resolve().parents[2] / "docs" / "assets" / "mehta-logo.png"
    if logo_path.is_file():
        b64 = base64.b64encode(logo_path.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    return ""


def _render_svg_page(spec: Dict, page_num: int = 1) -> str:
    sections = spec["sections"] if page_num == 1 else spec.get("page2_sections", spec["sections"])
    is_hw = spec.get("handwritten", False)
    mismatch = spec.get("needs_association_review", False)
    border_col = "#CE2029" if mismatch else "#3072C9"
    banner_bg = "#FFF1F2" if mismatch else "#DEF2FF"
    body_font = "'Segoe Print', 'Bradley Hand', 'Comic Sans MS', Georgia, serif" if is_hw else "'Inter', 'Segoe UI', Arial, sans-serif"
    ink_col = "#1B365D" if is_hw else "#142132"
    line_counter = 0
    logo_uri = _logo_data_uri()
    logo_header_el = (
        f'<rect x="30" y="28" width="142" height="54" rx="8" fill="#FFFFFF"/>'
        f'<image href="{logo_uri}" x="36" y="33" width="130" height="44" preserveAspectRatio="xMidYMid meet"/>'
        if logo_uri
        else '<rect x="30" y="28" width="142" height="54" rx="8" fill="#FFFFFF"/><text x="44" y="60" fill="#3072C9" font-size="13" font-weight="700">Dr. Mehta\'s</text>'
    )

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 1040" width="800" height="1040">',
        '<rect width="800" height="1040" fill="#FCFDFF"/>',
        f'<rect x="18" y="18" width="764" height="1004" rx="10" fill="#FFFFFF" stroke="{border_col}" stroke-width="2"/>',
        f'<rect x="18" y="18" width="764" height="76" rx="10" fill="{border_col}"/>',
        logo_header_el,
        f'<text x="186" y="50" fill="#FFFFFF" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="700">{_xml_escape(spec["header_dept"])}</text>',
        f'<text x="186" y="74" fill="#DEF2FF" font-family="Segoe UI, Arial, sans-serif" font-size="12.5">{_xml_escape(spec["title"])} · Page {page_num} of {spec["page_count"]}</text>',
        f'<rect x="36" y="112" width="728" height="54" rx="8" fill="{banner_bg}" stroke="{border_col}" stroke-opacity="0.35"/>',
        f'<text x="52" y="144" fill="#142132" font-family="Segoe UI, Arial, sans-serif" font-size="13.5" font-weight="600">{_xml_escape(spec["patient_banner"])}</text>',
        f'<text x="52" y="192" fill="#54595F" font-family="Segoe UI, Arial, sans-serif" font-size="12">Document ID: {_xml_escape(spec["doc_id"])}  |  Type: {_xml_escape(spec["doc_type"])}  |  Captured: {_xml_escape(spec["captured_at"])} by {_xml_escape(spec["captured_by"])}</text>',
    ]

    for heading, lines, (rx, ry, rw, rh) in sections:
        px = int(rx * 8.0)
        py = int(ry * 10.4)
        pw = int(rw * 8.0)
        ph = int(rh * 10.4)
        parts.append(
            f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="8" fill="#F8FAFC" stroke="#CBD5E1" stroke-dasharray="4 3"/>'
        )
        parts.append(
            f'<text x="{px + 16}" y="{py + 28}" fill="#3072C9" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="700">{_xml_escape(heading)}</text>'
        )
        ly = py + 58
        for ln in lines:
            line_counter += 1
            lid = f"L{line_counter:02d}"
            bbox_str = f"{px + 12},{ly - 16},{pw - 24},24"
            parts.append(
                f'<text id="{lid}" data-line-id="{lid}" data-bbox-px="{bbox_str}" data-handwritten="{"1" if is_hw else "0"}" x="{px + 18}" y="{ly}" fill="{ink_col}" font-family="{body_font}" font-size="13.5">{_xml_escape(ln)}</text>'
            )
            ly += 28

    parts.append(
        '<text x="48" y="996" fill="#64748B" font-family="Segoe UI, Arial, sans-serif" font-size="11.5">Original Hospital Document Preserved Unmodified · Hospital Companion Local Store (Read-Only Source View)</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def _render_png_preview(spec: Dict, out_png: Path) -> None:
    if not HAS_PIL:
        return
    img = Image.new("RGB", (800, 1040), (252, 253, 255))
    draw = ImageDraw.Draw(img)
    mismatch = spec.get("needs_association_review", False)
    border_col = (206, 32, 41) if mismatch else (48, 114, 201)
    banner_bg = (255, 241, 242) if mismatch else (222, 242, 255)
    draw.rectangle([18, 18, 782, 1022], fill=(255, 255, 255), outline=border_col, width=2)
    draw.rectangle([18, 18, 782, 94], fill=border_col)
    draw.text((40, 34), spec["header_dept"], fill=(255, 255, 255))
    draw.text((40, 60), f"{spec['title']} (Page 1/{spec['page_count']})", fill=(222, 242, 255))
    draw.rectangle([36, 112, 764, 166], fill=banner_bg, outline=border_col)
    draw.text((50, 132), spec["patient_banner"][:96], fill=(20, 33, 50))
    for heading, lines, (rx, ry, rw, rh) in spec["sections"]:
        px, py, pw, ph = int(rx * 8), int(ry * 10.4), int(rw * 8), int(rh * 10.4)
        draw.rectangle([px, py, px + pw, py + ph], fill=(248, 250, 252), outline=(203, 213, 225))
        draw.text((px + 14, py + 12), heading, fill=(48, 114, 201))
        ly = py + 38
        for ln in lines:
            draw.text((px + 16, ly), ln[:96], fill=(24, 42, 68))
            ly += 24
    img.save(out_png, format="PNG")


def generate_all_scans(scans_dir: Path, *, overwrite: bool = False) -> List[Dict]:
    scans_dir.mkdir(parents=True, exist_ok=True)
    manifest: List[Dict] = []
    for spec in SCAN_SPECS:
        doc_id = spec["doc_id"]
        pages: List[str] = []
        page_shas: List[str] = []
        for p in range(1, spec["page_count"] + 1):
            svg_name = f"{doc_id}_p{p}.svg"
            svg_path = scans_dir / svg_name
            if overwrite or not svg_path.exists():
                svg_text = _render_svg_page(spec, page_num=p)
                svg_bytes = svg_text.encode("utf-8")
                svg_path.write_bytes(svg_bytes)
            else:
                svg_bytes = svg_path.read_bytes()
            page_shas.append(hashlib.sha256(svg_bytes).hexdigest())
            pages.append(f"scans/{svg_name}")
        ts = spec["captured_at"]
        if "+" not in ts[10:] and not ts.endswith("Z"):
            ts = f"{ts}+05:30"
        manifest.append({
            **spec,
            "captured_at": ts,
            "scan_pages": pages,
            "scan_path": pages[0],
            "sha256": page_shas[0],
            "page_sha256s": page_shas,
        })
    return manifest


def extract_svg_measured_lines(svg_bytes: bytes) -> List[Dict[str, Any]]:
    """Rung 0 deterministic digital text + exact pixel bounding-box reader for SVG scan pages."""
    text_str = svg_bytes.decode("utf-8", errors="replace")
    # Reject XML entity / DTD expansion constructs safely
    if "<!DOCTYPE" in text_str.upper() or "<!ENTITY" in text_str.upper():
        return []
    try:
        root = ET.fromstring(text_str)
    except ET.ParseError:
        return []
    lines_out: List[Dict[str, Any]] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1]
        if tag != "text":
            continue
        lid = elem.attrib.get("data-line-id")
        bbox_raw = elem.attrib.get("data-bbox-px")
        txt = "".join(elem.itertext()).strip()
        if not txt:
            continue
        if lid and bbox_raw:
            try:
                parts_int = [int(v) for v in bbox_raw.split(",")]
                if len(parts_int) != 4:
                    continue
                bx, by, bw, bh = parts_int
            except ValueError:
                continue
            lines_out.append({
                "line_id": lid,
                "text": txt,
                "bbox_px": {"x": bx, "y": by, "w": bw, "h": bh, "page_w": 800, "page_h": 1040},
                "handwritten": elem.attrib.get("data-handwritten") == "1",
                "confidence": 0.88 if elem.attrib.get("data-handwritten") == "1" else 0.99,
            })
    return lines_out


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    out = generate_all_scans(root / "docs" / "scans")
    print(f"Generated {len(out)} clinical scan sets in {root / 'docs' / 'scans'}")
