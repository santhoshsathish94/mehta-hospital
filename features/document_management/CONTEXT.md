# Feature Context — `document_management` (Part B: Document Intake, Preservation & Association)

> **Parent Master Context:** [`../../CONTEXT.md`](../../CONTEXT.md) · **Feature Branch:** `feat/document-management`

## 1. Feature Responsibility
When paper forms or reports are scanned or uploaded from a patient's page, preserve the **exact original document** (`SHA-256` + immutable file), classify its document type, associate it with the relevant patient, and let staff correct document classification or **re-link a mis-associated document to the right patient** without losing the original file or its history.

## 2. Supported Hospital Document Types
1. `Initial Assessment` (handwritten & printed admission/triage forms)
2. `Doctor's Note` (OP/IP clinical progress & ward round sheets)
3. `Prescription` (medication charts & discharge prescriptions)
4. `Laboratory Report` (CBC, CRP, bilirubin, HbA1c, troponin, OGTT)
5. `Investigation Report` (X-Ray, 2D Echo, ECG, fetal NST)
6. `Discharge Summary`

## 3. Hard Invariants
1. **Original Preservation:** Original bytes in `docs/scans/` are never overwritten or altered; `sha256` is computed at intake and verified on retrieval.
2. **Re-link Without Data Loss or AI Coupling (Section 5):** `documents` owns zero AI columns. Re-associating a document from `wrong_patient_id` to `correct_patient_id` updates `documents.patient_id` with a required reason and appends an immutable `relink_patient` record in `audit_history` (any optional AI facts reference `source_doc_id` and follow automatically via SQL join).
3. **Classification Override:** Staff can update `doc_type` at any time (including when AI is `Offline`), recording `reclassify_document` in `audit_history`.

## 4. Owned Files in This Folder
- `CONTEXT.md` — Feature boundary & preservation invariants
- `TODO.md` — Feature checklist
- `sample_scans.py` — Generates realistic multi-page clinical scan assets (handwritten assessment sheets, lab tables, prescriptions, echo notes) in `docs/scans/`
- `doc_store.py` — `companion.sqlite3` document CRUD, SHA-256 verification, classification update, and wrong-patient re-linking
