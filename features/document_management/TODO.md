# Feature TODO — `document_management` (Part B: Document Intake, Preservation & Association)

- [ ] **1. Realistic Scanned Clinical Assets (`sample_scans.py` → `docs/scans/`)**
  - [ ] Generate crisp, high-legibility scanned clinical pages (handwritten Pediatric Initial Assessment for `MH-014825`, Fever/SpO2 chart, CBC/CRP Lab Report, Medication Prescription, Cardiology Echo/ECG sheet, Discharge Summary, plus 1 intentionally mis-associated lab slip for Nurse/MRD re-link review).
- [ ] **2. Document Store & Association Engine (`doc_store.py`)**
  - [ ] Store immutable document metadata (`doc_id`, `patient_id`, `title`, `doc_type`, `page_count`, `scan_path`, `sha256`, `captured_by`, `captured_at`, `association_confidence`, `needs_association_review`, `ai_status`).
  - [ ] Implement `upload_scan(...)`, `reclassify_document(...)`, and `relink_document_patient(...)` with append-only `audit_history`.
- [ ] **3. Feature Verification**
  - [ ] Verify SHA-256 immutability, document classification edit, and wrong-patient re-linking with preserved audit trail in `tests/test_hospital_companion.py`.
