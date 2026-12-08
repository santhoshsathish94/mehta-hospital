# Feature Context — `hms_readonly` (Part A: Existing HMS Read-Only Layer)

> **Parent Master Context:** [`../../CONTEXT.md`](../../CONTEXT.md) · **Assigned Clover Engineer Slot:** `GPU 0` (`:8791`)

## 1. Feature Responsibility
Connect to Dr. Mehta's Hospitals' existing Hospital Management System (HMS) database **strictly read-only** to retrieve approved patient identity, registration, encounter, admission/discharge status, ward/bed, and consulting doctor details — with **zero duplicate registration** and **zero write access**.

## 2. Hard Invariants
1. **Strictly Read-Only SQLite Connection:** Must open `existing_hms.sqlite3` via `sqlite3.connect(f"file:{path}?mode=ro", uri=True)` **and** execute `PRAGMA query_only = ON`.
2. **Write Rejection Proof:** Any `INSERT`, `UPDATE`, `DELETE`, or `ALTER` attempted through `HMSReadOnlyConnector` must raise `sqlite3.OperationalError` (`attempt to write a readonly database`).
3. **Zero Duplicate Registration:** Companion never exposes a "Create / Register New Patient" form. Registration staff continue using the existing HMS; Companion reads registered patients automatically.

## 3. Approved Read-Only HMS Schema (`hms_patients` & `hms_encounters`)
- `patient_id` (`MH-014825`, `MH-014902`, `MH-014940`, `MH-014788`, `MH-014611`, `MH-015004`)
- `full_name`, `age_display`, `sex`, `dob`, `blood_group`, `campus` (`Chetpet` | `Velappanchavadi`), `phone_masked`
- `encounter_id`, `department`, `ward`, `bed`, `assigned_doctor`, `admission_status` (`Admitted` | `Discharged` | `OP Consultation`), `admitted_at`, `discharged_at`, `known_allergies_hms`

## 4. Owned Files in This Folder
- `CONTEXT.md` — Feature boundary, schema, and read-only contract
- `TODO.md` — Feature checklist
- `seed_hms.py` — Generates temporary `existing_hms.sqlite3` test fixture (simulating the hospital's existing HMS)
- `hms_connector.py` — Read-only query adapter (`list_patients`, `get_patient`, `search_patients`, `verify_readonly_guard`)
