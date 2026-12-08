"""Universal Healthcare Data Standards (`HL7 FHIR R4`, `LOINC`, `UCUM`, `ICD-10-CM`, `SNOMED CT`, `NABH`)
and Verified Dr. Mehta's Hospitals Institutional Directory (stdlib only, `0B` parameters).
"""
from __future__ import annotations

import base64
import hashlib
import mimetypes
import re
import uuid
from typing import Any, Callable, Dict, List, Optional

FHIR_NS = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")


def _urn_uuid(key: str) -> str:
    return f"urn:uuid:{uuid.uuid5(FHIR_NS, f'mehta-companion:{key}')}"


def _ensure_tz(ts: str) -> str:
    if not ts:
        return "2026-04-12T08:30:00+05:30"
    if ts.endswith("Z") or "+" in ts[10:] or "-" in ts[11:]:
        return ts
    if len(ts) == 10:
        return f"{ts}T00:00:00+05:30"
    return f"{ts}+05:30"


MEHTA_HOSPITAL_PROFILE: Dict[str, Any] = {
    "legal_name": "Mehta Multispeciality Hospitals India Pvt. Ltd.",
    "brand_name": "Dr. Mehta's Hospitals",
    "founded_year": 1933,
    "founders": ["Dr. Anantrai Jayanatilal Mehta", "Dr. Savitha Ben Mehta"],
    "leadership": [
        {"name": "Mr. Dilip Mehta", "role": "Chairperson Emeritus"},
        {"name": "Dr. Sameer Mehta", "role": "Chairperson"},
        {"name": "Dr. Pranav Mehta", "role": "Director"},
        {"name": "Dr. Kannan N", "role": "Group Director, Academics & Medical Advisory"},
    ],
    "total_beds": "400+ (Chetpet 220+ · Velappanchavadi Global Campus 200 · 47-Bed Level-III NICU)",
    "specialties_count": "50+",
    "accreditations": [
        "NABH 6th Edition Accredited (Chetpet H-2016-0384)",
        "NABH 5th Edition Accredited (Velappanchavadi Global Campus)",
        "NABL Accredited Medical Testing Laboratory (ISO 15189, 2025–2029)",
        "NABH Accredited Emergency Department",
    ],
    "campuses": [
        {
            "id": "chetpet",
            "name": "Chetpet — Central Campus",
            "address": "No. 2/1, 2, 3, McNichols Road, 3rd Lane, Chetpet, Chennai – 600 031",
            "emergency_phone": "044 4005 4005",
            "switchboard": "044 4227 1001 / 1002 / 1003 / 1004 / 1005 / 1234",
            "appointments_mobile": "+91 98400 81326 / +91 73977 76331",
            "beds": 220,
            "centres_of_excellence": [
                "Pediatrics",
                "Obstetrics & Gynaecology",
                "Level-III NICU",
                "Pediatric Intensive Care Unit (PICU)",
                "Emergency Medicine",
            ],
        },
        {
            "id": "velappanchavadi",
            "name": "Velappanchavadi — Global Campus",
            "address": "No. 50, Poonamallee High Road, Velappanchavadi, Thiruverkadu, Chennai – 600 077",
            "emergency_phone": "044 4047 4047",
            "switchboard": "044 4047 4001 / 044 4047 4057",
            "appointments_mobile": "+91 87548 89666 / +91 98400 81326",
            "beds": 200,
            "centres_of_excellence": [
                "Cardiology & Cardiac Sciences",
                "Pediatrics",
                "Obstetrics & Gynaecology",
                "Level-III NICU",
                "Emergency Medicine",
            ],
        },
    ],
    "spoke_clinics_and_pharmacies": [
        "Ayanavaram Pharmacy Branch",
        "Vyasarpadi Consultation, Lab & Pharmacy Spoke",
        "Ayappakkam Consultation, Lab & Pharmacy Spoke",
    ],
    "room_and_ward_categories": [
        {"category": "General Ward", "code": "GEN", "typical_prefix": "GW"},
        {"category": "Semi-Private (Twin Sharing)", "code": "SEMI", "typical_prefix": "B"},
        {"category": "Private AC Room", "code": "PVT-AC", "typical_prefix": "P"},
        {"category": "Deluxe AC Room", "code": "DLX-AC", "typical_prefix": "D"},
        {"category": "Pediatric Intensive Care Unit (PICU)", "code": "PICU", "typical_prefix": "PICU"},
        {"category": "Level-III NICU (47 Beds)", "code": "NICU-L3", "typical_prefix": "NICU"},
        {"category": "Cardiac & Adult ICU / Step-Down", "code": "CCU", "typical_prefix": "C"},
        {"category": "Maternity & Birthing Suite", "code": "MAT", "typical_prefix": "M"},
    ],
}


MEHTA_DOCTORS_DIRECTORY: List[Dict[str, str]] = [
    {"name": "Dr. Gowrishankar N C", "role": "Head of Pediatrics & Pediatric Pulmonologist", "department": "Pediatrics", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "Mon–Sat 11:00 AM – 12:45 PM"},
    {"name": "Dr. Premkumar L K", "role": "Deputy Head of Pediatrics", "department": "Pediatrics", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "Mon–Sat 09:30 AM – 01:00 PM"},
    {"name": "Dr. Gnanabalan M", "role": "Senior Consultant Pediatrician", "department": "Pediatrics", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "Mon–Sat 10:00 AM – 05:00 PM"},
    {"name": "Dr. Thangavelu S", "role": "Senior Consultant Pediatrician", "department": "Pediatrics", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "Mon–Sat 11:30 AM – 01:30 PM"},
    {"name": "Dr. Divya M", "role": "Consultant Pediatrician", "department": "Pediatrics", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "Mon–Sat 02:00 PM – 05:00 PM"},
    {"name": "Dr. Manoj Kumar D", "role": "Deputy Head & Consultant, Pediatrics", "department": "Pediatrics", "campus": "Velappanchavadi", "languages": "Tamil, Telugu, English", "schedule": "Mon–Sat 09:00 AM – 03:00 PM"},
    {"name": "Dr. Vidhyasagar K", "role": "Consultant, Pediatrics", "department": "Pediatrics", "campus": "Velappanchavadi", "languages": "Tamil, Hindi, English", "schedule": "Mon–Sat 09:00 AM – 03:00 PM"},
    {"name": "Dr. Sasidaran K", "role": "HOD, Pediatric Intensive Care Unit (PICU)", "department": "PICU", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "24×7 Critical Care"},
    {"name": "Dr. Sandip Kumar", "role": "Consultant, PICU", "department": "PICU", "campus": "Chetpet", "languages": "Tamil, Hindi, English", "schedule": "24×7 Critical Care"},
    {"name": "Dr. Muthiah Periyakaruppan", "role": "Deputy Head & Consultant, PICU", "department": "PICU", "campus": "Velappanchavadi", "languages": "Tamil, English, Hindi", "schedule": "Mon–Sat 09:00 AM – 04:00 PM"},
    {"name": "Dr. Lakshmi V", "role": "Head & Senior Consultant, Level-III NICU", "department": "Neonatology (NICU)", "campus": "Chetpet", "languages": "Tamil, English, Hindi, Malayalam, Telugu", "schedule": "Mon–Sat 11:30 AM – 01:30 PM"},
    {"name": "Dr. Mangala Barathi", "role": "Consultant Neonatologist", "department": "Neonatology (NICU)", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "NICU Inpatient"},
    {"name": "Dr. Premalatha R", "role": "HOD & Senior Consultant, Obstetrics & Gynecology", "department": "Obstetrics & Gynecology", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "Mon–Sat 10:30 AM – 12:30 PM"},
    {"name": "Dr. Nandita A Thakkar", "role": "Senior Consultant, Obstetrics & Gynecology", "department": "Obstetrics & Gynecology", "campus": "Chetpet", "languages": "Tamil, Gujarati, Hindi, Kutchi, English", "schedule": "Mon–Sat 06:00 PM – 07:00 PM"},
    {"name": "Dr. Priya Kannappan", "role": "Consultant, Obstetrics & Gynecology", "department": "Obstetrics & Gynecology", "campus": "Chetpet", "languages": "Tamil, English, Hindi", "schedule": "Mon–Sat 11:00 AM – 03:00 PM"},
    {"name": "Dr. Devinivetha S", "role": "Consultant, Obstetrics & Gynecology", "department": "Obstetrics & Gynecology", "campus": "Velappanchavadi", "languages": "Tamil, Hindi, English", "schedule": "Mon–Sat 03:00 PM – 08:00 PM"},
    {"name": "Dr. Naveen Raja R", "role": "Senior Consultant, Cardiology", "department": "Cardiology", "campus": "Chetpet", "languages": "Tamil, English, Telugu", "schedule": "Mon–Sat Cardiac OPD & Cath Lab"},
    {"name": "Dr. Vandhanaa Natarajan", "role": "Consultant, Pediatric Cardiology", "department": "Pediatric Cardiology", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "Mon–Sat Pediatric Echo"},
    {"name": "Dr. Rajesh Kumar R", "role": "Consultant, Pediatric Cardiology", "department": "Pediatric Cardiology", "campus": "Velappanchavadi", "languages": "Tamil, English", "schedule": "Mon–Sat By Appointment"},
    {"name": "Dr. Navin Balasubramanian", "role": "Head & Senior Consultant, Orthopedics", "department": "Orthopedics", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "Mon–Sat 10:00 AM – 01:00 PM"},
    {"name": "Dr. Ilavarasan M D", "role": "Senior Consultant & Orthopedic Surgeon", "department": "Orthopedics", "campus": "Chetpet", "languages": "Tamil, English, Hindi", "schedule": "Mon–Sat 04:00 PM – 05:00 PM"},
    {"name": "Dr. Goutham Kumar A P", "role": "Consultant, Internal Medicine & Diabetology (MD, CCDM)", "department": "Internal Medicine & Diabetology", "campus": "Chetpet", "languages": "Tamil, English", "schedule": "Mon–Sat 12:00 PM – 07:00 PM"},
    {"name": "Dr. Rose Raichel M", "role": "Senior Consultant, Internal Medicine", "department": "Internal Medicine", "campus": "Velappanchavadi", "languages": "Tamil, English, Hindi", "schedule": "Mon–Sat Morning OPD"},
    {"name": "Dr. Divya Bharathi Manamohan", "role": "Head & Consultant, Emergency Medicine", "department": "Emergency Medicine", "campus": "Velappanchavadi", "languages": "Tamil, English, Hindi", "schedule": "24×7 Emergency"},
    {"name": "Dr. Lydia Jeris W", "role": "Consultant, NABL Pathology", "department": "Pathology", "campus": "Velappanchavadi", "languages": "Tamil, English", "schedule": "Mon–Sat 09:30 AM – 04:30 PM"},
    {"name": "Dr. Pushkala Subramanian", "role": "Consultant, NABL Microbiology", "department": "Microbiology", "campus": "Velappanchavadi", "languages": "Tamil, Hindi, English", "schedule": "NABL Lab Signatory"},
    {"name": "Dr. Ajith Shankar P S", "role": "Consultant, Radiology & Imaging Sciences", "department": "Radiology", "campus": "Velappanchavadi", "languages": "Tamil, English", "schedule": "CT / MRI / Digital X-Ray / USG"},
]


# Official LOINC + UCUM mapping (exact dimensional match to printed report units)
LOINC_CATALOG: Dict[str, Dict[str, str]] = {
    "Temperature": {"loinc": "8310-5", "display": "Body temperature", "ucum": "Cel", "panel": "LOINC 85353-1 Vital Signs"},
    "16:30 Ward Temp Trend": {"loinc": "8310-5", "display": "Body temperature (serial)", "ucum": "Cel", "panel": "LOINC 85353-1 Vital Signs"},
    "Heart Rate": {"loinc": "8867-4", "display": "Heart rate", "ucum": "/min", "panel": "LOINC 85353-1 Vital Signs"},
    "SpO2 (Room Air)": {"loinc": "59408-5", "display": "Oxygen saturation in Arterial blood by Pulse oximetry", "ucum": "%", "panel": "LOINC 85353-1 Vital Signs"},
    "Recorded Weight": {"loinc": "29463-7", "display": "Body weight", "ucum": "kg", "panel": "LOINC 85353-1 Vital Signs"},
    "Maternal Blood Pressure": {"loinc": "85354-9", "display": "Blood pressure panel", "ucum": "mm[Hg]", "panel": "LOINC 85353-1 Vital Signs"},
    "Seated Blood Pressure": {"loinc": "85354-9", "display": "Blood pressure panel", "ucum": "mm[Hg]", "panel": "LOINC 85353-1 Vital Signs"},
    "Hemoglobin (Hb)": {"loinc": "718-7", "display": "Hemoglobin [Mass/volume] in Blood", "ucum": "g/dL", "panel": "CBC (NABL ISO 15189)"},
    "Packed Cell Volume (PCV)": {"loinc": "4544-3", "display": "Hematocrit [Volume Fraction] of Blood", "ucum": "%", "panel": "CBC (NABL ISO 15189)"},
    "Total WBC Count": {"loinc": "26464-8", "display": "Leukocytes [#/volume] in Blood", "ucum": "/uL", "panel": "CBC (NABL ISO 15189)"},
    "Platelet Count": {"loinc": "26515-7", "display": "Platelets [#/volume] in Blood", "ucum": "/uL", "panel": "CBC (NABL ISO 15189)"},
    "C-Reactive Protein (CRP)": {"loinc": "1988-5", "display": "C reactive protein [Mass/volume] in Serum or Plasma", "ucum": "mg/L", "panel": "Acute Phase Biochemistry"},
    "12h Blood Culture": {"loinc": "600-7", "display": "Bacteria identified in Blood by Culture", "ucum": "", "panel": "NABL Microbiology"},
    "HbA1c (HPLC)": {"loinc": "4548-4", "display": "Hemoglobin A1c/Hemoglobin.total in Blood", "ucum": "%", "panel": "Diabetes Panel"},
    "LDL Cholesterol": {"loinc": "13457-7", "display": "Cholesterol in LDL [Mass/volume] in Serum or Plasma", "ucum": "mg/dL", "panel": "Lipid Panel"},
    "Total Serum Bilirubin": {"loinc": "1975-2", "display": "Bilirubin.total [Mass/volume] in Serum or Plasma", "ucum": "mg/dL", "panel": "Neonatal Bilirubin"},
    "hs-Troponin-I": {"loinc": "89579-7", "display": "Troponin I.cardiac [Mass/volume] in Serum or Plasma by High sensitivity method", "ucum": "ng/L", "panel": "Cardiac Biomarkers"},
    "2D Echo LVEF": {"loinc": "10230-1", "display": "Left ventricular Ejection fraction by 2D Echo", "ucum": "%", "panel": "DICOM US Echocardiography"},
    "Fetal NST (20 min)": {"loinc": "55283-6", "display": "Fetal Heart rate non-stress test", "ucum": "", "panel": "Antenatal Cardiotocography"},
    "Chest Radiograph": {"loinc": "36643-5", "display": "XR Chest 2 Views", "ucum": "", "panel": "DICOM DX Radiology"},
    "Post-Op Check X-Ray": {"loinc": "37637-6", "display": "XR Tibia and Fibula", "ucum": "", "panel": "DICOM DX Radiology"},
}


ABDM_HI_TYPE_BY_DOCTYPE: Dict[str, Dict[str, str]] = {
    "Initial Assessment": {
        "abdm_hi_type": "HealthDocumentRecord",
        "nabh_clause": "NABH Inpatient Initial Medical & Nursing Assessment",
        "loinc_doc_code": "47039-3",
    },
    "Doctor's Note": {
        "abdm_hi_type": "OPConsultRecord",
        "nabh_clause": "NABH Clinical Consultation & Progress Record",
        "loinc_doc_code": "11488-4",
    },
    "Prescription": {
        "abdm_hi_type": "PrescriptionRecord",
        "nabh_clause": "NABH Standardized Legible Medication Order",
        "loinc_doc_code": "57833-6",
    },
    "Laboratory Report": {
        "abdm_hi_type": "DiagnosticReportRecord",
        "nabh_clause": "NABL ISO 15189:2022 — Verified Diagnostic Laboratory Report",
        "loinc_doc_code": "11502-2",
    },
    "Investigation Report": {
        "abdm_hi_type": "DiagnosticReportRecord",
        "nabh_clause": "DICOM / Standardized Imaging & Cardiac Investigation Report",
        "loinc_doc_code": "18748-4",
    },
    "Discharge Summary": {
        "abdm_hi_type": "DischargeSummaryRecord",
        "nabh_clause": "NABH Standardized Discharge Summary",
        "loinc_doc_code": "18842-5",
    },
}


UNIVERSAL_STANDARDS_SUMMARY: List[Dict[str, str]] = [
    {
        "domain": "Patient Identity & Admission",
        "standard": "HL7 FHIR R4 Patient/Encounter + ABDM ABHA + HL7 v2 ADT (A01/A02/A03/A04)",
        "custom_adapter": "Maps legacy HMS SQL columns via hms_field_mapping.toml + Code-128 UHID stickers",
    },
    {
        "domain": "Vital Signs & Nursing Charts",
        "standard": "LOINC 85353-1 Vital Signs Panel + UCUM units + Pediatric PEWS / Adult NEWS2",
        "custom_adapter": "Reads paper/digital 4-hourly observation & intake-output sheets",
    },
    {
        "domain": "Initial Intake Assessment",
        "standard": "NABH Initial Assessment + ABDM HealthDocumentRecord (LOINC 47039-3)",
        "custom_adapter": "Preserves handwritten triage forms while indexing allergies, pain & fall-risk",
    },
    {
        "domain": "Pathology & Microbiology",
        "standard": "NABL ISO 15189 + ABDM DiagnosticReportRecord + LOINC analyte codes + UCUM",
        "custom_adapter": "Rung 0 native PDF/SVG parser extracts born-digital LIS tables with 0 AI",
    },
    {
        "domain": "Radiology & Cardiology Scans",
        "standard": "DICOM Study/Modality (DX, US, CT, MR, ECG) + LOINC 18748-4 Imaging Report",
        "custom_adapter": "Links report PDFs/scans to encounter UHID and study accession numbers",
    },
    {
        "domain": "Prescriptions & MAR",
        "standard": "ABDM PrescriptionRecord + FHIR MedicationRequest + SNOMED CT route",
        "custom_adapter": "Captures handwritten/printed drug orders strictly as stated (no auto-dosing)",
    },
    {
        "domain": "Discharge Summary",
        "standard": "NABH Standardized Summary + ABDM DischargeSummaryRecord + ICD-10-CM",
        "custom_adapter": "Connects historical & current discharge summaries with campus emergency contacts",
    },
]


def enrich_fact_loinc(label: str) -> Optional[Dict[str, str]]:
    return LOINC_CATALOG.get(label)


def _guess_mime(scan_path: str) -> str:
    if scan_path.endswith(".svg"):
        return "image/svg+xml"
    ctype, _ = mimetypes.guess_type(scan_path)
    return ctype or "application/octet-stream"


NUMERIC_RE = re.compile(r"^[+-]?\d+(?:,\d{3})*(?:\.\d+)?$")


def build_fhir_r4_patient_bundle(
    patient: Dict[str, Any],
    documents: List[Dict[str, Any]],
    facts: Optional[List[Dict[str, Any]]] = None,
    page_bytes_loader: Optional[Callable[[str], Optional[bytes]]] = None,
) -> Dict[str, Any]:
    """Generate a strictly valid HL7 FHIR R4 Collection Bundle for a patient."""
    pid = patient["patient_id"]
    org_url = _urn_uuid(f"org:{patient['campus'].lower()}")
    pat_url = _urn_uuid(f"patient:{pid}")
    enc_url = _urn_uuid(f"encounter:{patient['encounter_id']}")

    gender_map = {"male": "male", "female": "female"}
    pat_res: Dict[str, Any] = {
        "resourceType": "Patient",
        "id": pid,
        "identifier": [
            {"system": "https://mehtahospital.com/uhid", "value": pid},
            *(
                [{"system": "https://healthid.abdm.gov.in", "value": patient["abha_address"]}]
                if patient.get("abha_address")
                else []
            ),
        ],
        "name": [{"text": patient["full_name"]}],
        "gender": gender_map.get(patient.get("sex", "").lower(), "unknown"),
    }
    if patient.get("dob"):
        pat_res["birthDate"] = patient["dob"]

    reason_entry: Dict[str, Any] = {"text": patient.get("visit_reason_hms", "")}
    if patient.get("icd10_code"):
        reason_entry["coding"] = [
            {"system": "http://hl7.org/fhir/sid/icd-10-cm", "code": patient["icd10_code"]}
        ]

    entries: List[Dict[str, Any]] = [
        {
            "fullUrl": org_url,
            "resource": {
                "resourceType": "Organization",
                "id": f"mehta-{patient['campus'].lower()}",
                "name": f"Dr. Mehta's Hospitals — {patient['campus']} Campus",
                "identifier": [{"system": "https://mehtahospital.com/campus", "value": patient["campus"].lower()}],
            },
        },
        {"fullUrl": pat_url, "resource": pat_res},
        {
            "fullUrl": enc_url,
            "resource": {
                "resourceType": "Encounter",
                "id": patient["encounter_id"],
                "status": "finished" if patient["admission_status"] == "Discharged" else "in-progress",
                "class": {
                    "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                    "code": "AMB" if "OP" in patient["admission_status"] else "IMP",
                },
                "subject": {"reference": pat_url},
                "serviceProvider": {"reference": org_url},
                "serviceType": {"text": patient["department"]},
                "location": [
                    {
                        "location": {
                            "display": f"{patient['campus']} · {patient['ward']} · {patient.get('room_category', '')} · Bed {patient['bed']}"
                        }
                    }
                ],
                "reasonCode": [reason_entry],
            },
        },
    ]

    for doc in documents:
        if doc.get("needs_association_review"):
            continue
        hi_meta = ABDM_HI_TYPE_BY_DOCTYPE.get(doc["doc_type"], ABDM_HI_TYPE_BY_DOCTYPE["Initial Assessment"])
        doc_url = _urn_uuid(f"doc:{doc['doc_id']}")
        raw_b = page_bytes_loader(doc["doc_id"]) if page_bytes_loader else None
        sha1_b64 = base64.b64encode(hashlib.sha1(raw_b).digest()).decode("ascii") if raw_b else None

        attachment: Dict[str, Any] = {
            "contentType": _guess_mime(doc["scan_path"]),
            "url": doc["scan_path"],
            "extension": [
                {
                    "url": "https://mehtahospital.com/fhir/StructureDefinition/sha256-hex",
                    "valueString": doc["sha256"],
                }
            ],
        }
        if sha1_b64:
            attachment["hash"] = sha1_b64

        entries.append(
            {
                "fullUrl": doc_url,
                "resource": {
                    "resourceType": "DocumentReference",
                    "id": doc["doc_id"],
                    "status": "current",
                    "type": {
                        "coding": [
                            {
                                "system": "http://loinc.org",
                                "code": hi_meta["loinc_doc_code"],
                                "display": doc["doc_type"],
                            }
                        ],
                        "text": f"{doc['doc_type']} ({hi_meta['abdm_hi_type']})",
                    },
                    "subject": {"reference": pat_url},
                    "date": _ensure_tz(doc["captured_at"]),
                    "description": doc["title"],
                    "content": [{"attachment": attachment}],
                },
            }
        )

    for f in facts or []:
        loinc_info = enrich_fact_loinc(f["label"])
        status_map = {
            "ai_unreviewed": "preliminary",
            "human_confirmed": "final",
            "human_corrected": "corrected",
        }
        code_obj: Dict[str, Any] = {"text": f["label"]}
        if loinc_info:
            code_obj["coding"] = [
                {"system": "http://loinc.org", "code": loinc_info["loinc"], "display": loinc_info["display"]}
            ]

        obs_res: Dict[str, Any] = {
            "resourceType": "Observation",
            "id": f["fact_id"],
            "status": status_map.get(f["review_status"], "preliminary"),
            "code": code_obj,
            "subject": {"reference": pat_url},
            "derivedFrom": [{"reference": _urn_uuid(f"doc:{f['source_doc_id']}")}],
            "note": [
                {
                    "text": f"Provenance: {f['review_status']} (source p.{f['source_page']}, coord={f['coordinate_source']})"
                }
            ],
        }

        val_clean = str(f["value"]).replace(",", "").strip()
        ucum_code = loinc_info["ucum"] if loinc_info and loinc_info["ucum"] else ""
        if NUMERIC_RE.match(val_clean) and ucum_code:
            obs_res["valueQuantity"] = {
                "value": float(val_clean) if "." in val_clean else int(val_clean),
                "unit": f.get("unit") or ucum_code,
                "system": "http://unitsofmeasure.org",
                "code": ucum_code,
            }
        else:
            obs_res["valueString"] = f"{f['value']} {f.get('unit', '')}".strip()

        if f.get("flag") in ("H", "L"):
            obs_res["interpretation"] = [
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                            "code": f["flag"],
                        }
                    ]
                }
            ]

        entries.append({"fullUrl": _urn_uuid(f"obs:{f['fact_id']}"), "resource": obs_res})

    return {
        "resourceType": "Bundle",
        "id": f"bundle-{pid.lower()}",
        "type": "collection",
        "timestamp": _ensure_tz("2026-04-12T18:00:00+05:30"),
        "entry": entries,
    }
