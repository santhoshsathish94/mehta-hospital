# CONTEXT.md — Mehta Hospital · Hospital Companion

## 1. System Overview & Problem Statement
At **Dr. Mehta's Hospitals** (`Chetpet` & `Velappanchavadi`), a patient's story currently lives across two worlds:
- **Existing Hospital Software (HMS):** Registration (`UHID` / `MH-*`), encounter & admission status, ward/bed assignment, consulting doctor, billing/operational metadata.
- **Paper & Uploaded Clinical Records:** Handwritten initial assessment sheets, OP/IP doctors' progress notes, medication prescriptions, pathology/biochemistry laboratory reports, radiology/echo investigation reports, and discharge summaries.

**Hospital Companion** bridges both into **one calm, organised Patient View** without changing how registration desks, nurses, medical records staff, or doctors already work.

---

## 2. Repository Hierarchy (Master vs. Feature Context & Todo)
- **Repository Root (Master):** [`AGENTS.md`](./AGENTS.md), [`CONTEXT.md`](./CONTEXT.md), and [`TODO.md`](./TODO.md) define cross-cutting clinical boundaries, brand palette, and release milestones.
- **Per-Feature Folders (1 Feature = 1 Isolated Context + Todo + 1 Assigned GPU Agent):**
  1. [`features/hms_readonly/`](./features/hms_readonly/) ([`CONTEXT.md`](./features/hms_readonly/CONTEXT.md) · [`TODO.md`](./features/hms_readonly/TODO.md)) — **Part A (`GPU 0 :8791`):** Strictly read-only HMS SQLite connector & temporary hospital fixture.
  2. [`features/document_management/`](./features/document_management/) ([`CONTEXT.md`](./features/document_management/CONTEXT.md) · [`TODO.md`](./features/document_management/TODO.md)) — **Part B (`GPU 1 :8792`):** Immutable scanned document intake (`SHA-256`), classification, and wrong-patient re-linking.
  3. [`features/ai_understanding/`](./features/ai_understanding/) ([`CONTEXT.md`](./features/ai_understanding/CONTEXT.md) · [`TODO.md`](./features/ai_understanding/TODO.md)) — **Part C (`GPU 2 :8793 + :8794 HG8 Vision`):** Source-traceable non-diagnostic AI extraction, human review/correction audit history, and offline queue.
  4. [`features/patient_companion_ui/`](./features/patient_companion_ui/) ([`CONTEXT.md`](./features/patient_companion_ui/CONTEXT.md) · [`TODO.md`](./features/patient_companion_ui/TODO.md)) — **Unified UI (`GPU 3 :8797`):** `mehtahospital.com`-themed Apple-simple workspace for Doctors, Nurses/MRD, Registration, IT/Admin, plus the 7-Step Pilot Explainer.

---

## 3. Architecture (Radical Simplicity — 3 Clean Pieces)

```
┌─────────────────────────────────────────────────────────────────────────┐
│  1. Existing Hospital HMS (Read-Only SQLite View: existing_hms.sqlite3) │
│     opened via `file:...?mode=ro` + `PRAGMA query_only = ON`            │
│     • patients, encounters, wards/beds, doctors (ZERO WRITES ALLOWED)   │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ Read-Only Sync
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  2. Hospital Companion Local Store (`companion.sqlite3` + `scans/`)     │
│     • `documents`: immutable original scan/SVG/PNG, SHA-256, doc_type,  │
│       linked `patient_id`, `ai_status` (`extracted` | `queued_offline`) │
│     • `extracted_facts`: category, label, value, unit, source_doc_id,   │
│       source_page, source_region, confidence, review_status             │
│       (`ai_unreviewed` | `human_confirmed` | `human_corrected`),        │
│       original_ai_value (always preserved!)                             │
│     • `audit_history`: immutable log of fact confirmations, edits,      │
│       document type re-classifications, and wrong-patient re-links      │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ HTTP JSON API + Static Offline Snapshot
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  3. Apple-Simple Clinical Web UI (`web/index.html`, `styles.css`,       │
│     `app.js`) + Optional Live Clover 4-GPU Qwen4 + HG8 Vision Connector │
│     • Unified Patient View (Doctor / Nurse & MRD / Registration / IT)   │
│     • Side-by-Side Original Scanned Document Viewer with Page/Region    │
│       Highlight (`↗ Source Page`)                                       │
│     • Live `AI Service: Online (4× GPU) | Busy | Offline` Control       │
│     • `How It Works & 7-Step Pilot` Interactive Stakeholder Guide       │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Official `mehtahospital.com` Brand Palette & UI Tokens
Extracted directly from `https://mehtahospital.com/`:
- `--mehta-blue`: `#3072C9` (Primary clinical action & header accent)
- `--mehta-cyan`: `#00AFD0` (Secondary informational highlight)
- `--mehta-sky`: `#DEF2FF` (Soft active selection & HMS badge surface)
- `--mehta-green`: `#278522` (Verified clinical status & Clover/Mehta leaf harmony)
- `--mehta-leaf`: `#89C53F` (Pilot step completion & positive indicator)
- `--mehta-mint`: `#F4FCFA` (Calm verified summary tint)
- `--mehta-alert`: `#CE2029` (Allergy / out-of-range lab / offline alert)
- `--surface-bg`: `#F6F9FB` · `--surface-card`: `#FFFFFF` · `--ink`: `#142132` · `--muted`: `#54595F`

**Words vs. Symbols Rule:**
- Always show explicit **words** for clinical meaning, provenance, and actions (`Admitted`, `HMS Read-Only`, `AI Extracted · Needs Review`, `Verified by Clinician`, `Confirm`, `Edit Value`, `Re-link Patient`, `Scan / Upload Document`).
- Pair with crisp inline **SVG symbols** where visual orientation speeds scanning (status dot, `↗` source jump, document-category glyph, lock icon on HMS fields, warning triangle on allergies).

---

## 4. Temporary Clinical & HMS Dataset (6 Realistic Patients + Scanned Documents)
1. **`MH-014825` — Aarav Subramanian (7y M · Pediatric Ward · Bed `B-12` · `Dr. Kumar` · `Admitted`)**
   - Matches the reference Mehta Hospital Companion specification (`12` linked documents represented via rich multi-page clinical scans + structured records: Handwritten Pediatric Initial Assessment, Fever & SpO2 Observation Chart, CBC + CRP Lab Report, Pediatric Amoxicillin-Clavulanate & Paracetamol Prescription, Chest X-Ray Investigation Note, Previous OP History, etc., plus **1 intentionally mis-associated lab slip** in the Nurse/MRD Review Queue to demonstrate 1-click wrong-patient re-linking with full audit preservation!).
2. **`MH-014902` — Lakshmi Narayanan (62y F · Cardiology Step-Down · Bed `C-04` · `Dr. Meenakshi Sundaram` · `Admitted`)**
   - 2D Echo & 12-Lead ECG Investigation Report, Diabetic & Antihypertensive Medication Sheet, Troponin-I / HbA1c Lab Panel, Handwritten Cardiology Ward Round Note.
3. **`MH-014940` — Kavya Raghavan (29y F · Obstetrics & Gynecology · Bed `M-08` · `Dr. Priya Venkatesh` · `Admitted`)**
   - Antenatal 36-Week Assessment Form, OGTT & Hemoglobin Lab Report, Fetal NST Investigation Summary, Obstetric Medication & Iron/Calcium Chart.
4. **`MH-014788` — Baby of Divya Karthik (14d M · NICU · Warmer `N-03` · `Dr. Senthil Nathan` · `Admitted`)**
   - Neonatal Bilirubin & Phototherapy Chart, Handwritten NICU Feeding & Weight Sheet, Newborn Screening Lab Report.
5. **`MH-014611` — Sundararajan V. (54y M · Orthopedics · `Discharged` · `Dr. Arvind Rajagopal` · Chetpet Campus)**
   - Post-op Right Tibial ORIF Discharge Summary, Digital X-Ray Report, Physiotherapy & Analgesic Prescription.
6. **`MH-015004` — Ananya Krishnan (4y F · Pediatric OP · `OP Consultation` · `Dr. Kumar` · Velappanchavadi Campus)**
   - Wheeze / Nebulisation OP Assessment Note, Allergy History (`Dust mites / Ibuprofen sensitivity`), Pediatric Inhaler Spacer Prescription.

---

## 5. Clover 4-GPU Telemetry Contract
Every call to Clover (`Qwen4-35B-A3B-HG4` on GPUs `0..3` `:8791,:8792,:8793,:8797` + `vision_encoder.hg8` on `:8794`) logs structured metrics into `telemetry/clover_engineering_metrics.json`:
- Models, organs, & tools used vs. unused
- Active parallel GPU instance count (`4`), `clubbed_hits`, `batched_requests`
- Prefill & decode throughput (`tok/s`), `L0_in` vision soft tokens
- Cycle / retry count per engineering & extraction task
