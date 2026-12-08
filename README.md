# Dr. Mehta's Hospitals — Hospital Companion

> *A calm, non-disruptive patient information layer bringing existing HMS records and scanned clinical documents together into one organised view — without replacing hospital software or workflows.*

## Key Highlights

- **Supports Existing Hospital Workflows (Never Replaces Them):** Connects strictly **read-only** (`mode=ro` + `PRAGMA query_only=ON`) to the existing Hospital Management System (HMS) via configurable `hms_field_mapping.toml`. Zero duplicate patient registration; zero automatic changes to hospital records.
- **Grounded in Dr. Mehta's Hospitals' Real Structure & Universal Clinical Standards:**
  - **2 Campuses (`400+` beds):** Chetpet Central Campus (`044 4005 4005`) & Velappanchavadi Global Campus (`044 4047 4047`) + Spoke Clinics, `47-Bed Level-III NICU`, `PICU`, `Deluxe AC / Private AC / Semi-Private / General` wards, and `27` published consultant specialists (`HOSPITAL_DATA_AND_STANDARDS.md`).
  - **Universal Healthcare Interoperability:** Built on **HL7 FHIR R4 (`NRCeS ABDM v7.0`)**, **NABH 6th Edition** (`AAC.4` Initial Assessment & `AAC.14` 14-Field Discharge Summary), **NABL ISO 15189**, **LOINC**, **UCUM**, **SNOMED CT**, **ICD-10**, and **DICOM**, with 1-click **FHIR R4 Bundle** export (`/api/patients/<uhid>/fhir-bundle`).
- **4-Rung Component Ladder (Deterministic Libraries First, AI Strictly Optional):**
  - **Rung 0 (`0B` Core — Always On):** Read-only SQLite/SQL, contextual Patient-Page scan linking, `MH-\d{6}` / barcode UHID verification, native SVG/PDF text & bounding boxes, and stdlib **`SQLite FTS5`** (`bm25` + `trigram`) full-text search. Runs 100% smoothly with `AI_PROVIDER=off`.
  - **Rung 1 (Classical CPU OCR):** `RapidOCR` (`onnxruntime`, Apache-2.0) for printed scans without a digital text layer.
  - **Rung 2 & 3 (Optional Hot-Swappable Document-AI):** Swappable via 1 line in `companion.toml` (`MODEL_SELECTION_RESEARCH.md`), enforcing `>= 0.90` line-box coordinate verification (`never draw a guessed box`), `SHA-256` `T=0` dedup caching, `AI Extracted · Needs Review` badges, immutable human correction history, and 100% graceful operation when AI is `Busy` or `Offline`.

## Quick Start (Pure Python 3.11+ Stdlib — Zero Required External Packages)

```bash
# Run with default configuration (Rung 0 Core + Verified Layout Extractor)
python backend/server.py

# Or run in 100% Zero-AI Mode (Pilot Steps 1–4: Rung 0 Deterministic Core Only)
AI_PROVIDER=off python backend/server.py
```

Open **`http://127.0.0.1:8840`** in any browser.

## Running Verification Suite

```bash
pytest -q
```
