# Feature TODO — `hms_readonly` (Part A: Existing HMS Read-Only Layer)

- [ ] **1. Temporary HMS Fixture (`seed_hms.py`)**
  - [ ] Seed 6 realistic Dr. Mehta's Hospitals patients (`MH-014825` Aarav Subramanian `Pediatric · Bed B-12 · Dr. Kumar · Admitted` + Cardiology, OBGY, NICU, Orthopedics, Pediatric OP across Chetpet & Velappanchavadi).
- [ ] **2. Read-Only Connector (`hms_connector.py`)**
  - [ ] Enforce `mode=ro` URI + `PRAGMA query_only = ON` on every connection (`features/hms_readonly/`).
  - [ ] Provide `list_patients(status, campus, query)`, `get_patient(patient_id)`, and `get_hms_sync_health()`.
  - [ ] Provide `verify_readonly_guard()` self-check proving writes are rejected by SQLite.
- [ ] **3. Feature Verification**
  - [ ] Pass read-only mutation-rejection and zero-duplicate-registration unit tests in `tests/test_hospital_companion.py`.
