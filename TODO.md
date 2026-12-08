# TODO.md — Mehta Hospital · Hospital Companion

## Master Engineering Checklist (`Context → Direction → Execution → Outcome → Growth`)

- [x] **1. Architecture & Model-Selection Governance**
  - [x] Establish master `AGENTS.md`, `CONTEXT.md`, `TODO.md`, `MODEL_SELECTION_RESEARCH.md`, and `companion.toml`.
  - [x] Isolate all 4 features into dedicated Git worktrees and feature branches (`feat/hms-readonly`, `feat/document-management`, `feat/patient-companion-ui`, `feat/ai-understanding`).

- [ ] **2. `feat/hms-readonly` — Existing HMS Read-Only Layer (PR #1)**
  - [ ] Seed temporary Dr. Mehta's Hospitals SQLite fixture (`6` patients across `Chetpet` & `Velappanchavadi`, including `MH-014825` Pediatric Bed `B-12` `Dr. Kumar`).
  - [ ] Build `HMSReadOnlyConnector` enforcing `mode=ro` + `PRAGMA query_only = ON` and zero duplicate patient registration.

- [ ] **3. `feat/document-management` — Zero-AI Document Intake & Association (PR #2)**
  - [ ] Generate crisp multi-page clinical scan sheets (`docs/scans/`) with measured SVG text bounding boxes.
  - [ ] Build `DocumentStore` (`zero` AI columns in `documents`, `SHA-256` verification, patient-page contextual linking, `MH-\d{6}` header mismatch check, 1-click doc-type tagger, wrong-patient re-link with required reason & append-only `audit_history`).

- [ ] **4. `feat/patient-companion-ui` — Unified Clinical Workspace & 7-Step Pilot Guide (PR #3)**
  - [ ] Build `backend/server.py` + `docs/` (`index.html`, `styles.css`, `app.js`) using official `mehtahospital.com` palette (`#3072C9`, `#00AFD0`, `#278522`, `#89C53F`, `#F6F9FB`, `#CE2029`) and clear clinical words + purposeful SVG symbols.
  - [ ] Prove complete, smooth Zero-AI operation (`AI_PROVIDER=none`) across Doctor, Nurse/MRD, Registration, IT/Admin, and 7-Step Pilot views **before** merging the optional AI plug-in.

- [ ] **5. `feat/ai-understanding` — Optional Hot-Swappable Document-AI Layer (PR #4, Merged Last)**
  - [ ] Implement `DocumentUnderstandingProvider` (`none` | `verified_layout_ocr` | `openai_compat`), `extraction_runs` model-version provenance, line-ID coordinate verification gate (`never draw a guessed box`), non-diagnostic sanitizer, human review/correction history, and offline replay queue.

- [ ] **6. Verification & Independent QA Sign-Off**
  - [ ] Pass `pytest` (`test_no_builder_leak.py`, `test_import_boundaries.py`, `test_runs_without_ai.py`, `test_hospital_companion.py`).
  - [ ] Visually verify every view and interaction via Playwright, complete Final QA Sign-Off, and publish to GitHub + GitHub Pages.
