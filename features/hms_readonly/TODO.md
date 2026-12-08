# Feature TODO — `hms_readonly` (Part A: Existing HMS Read-Only Layer)

- [x] **1. Temporary HMS Fixture (`seed_hms.py`)**
  - [x] Seed 6 realistic Dr. Mehta's Hospitals patients (`MH-014825` Aarav Subramanian `Pediatric · Bed B-12 · Dr. Kumar · Admitted` + Cardiology, OBGY, NICU, Orthopedics, Pediatric OP across Chetpet & Velappanchavadi).
- [x] **2. Read-Only Connector (`hms_connector.py`)**
  - [x] Enforce `mode=ro` URI + `PRAGMA query_only = ON` on every connection (`features/hms_readonly/`).
  - [x] Provide `list_patients(status, campus, query)`, `get_patient(patient_id)`, and `get_hms_sync_health()`.
  - [x] Provide `verify_readonly_guard()` self-check proving writes are rejected by SQLite.
- [x] **3. Feature Verification**
  - [x] Pass read-only mutation-rejection and zero-duplicate-registration unit tests in `tests/test_hospital_companion.py`.
