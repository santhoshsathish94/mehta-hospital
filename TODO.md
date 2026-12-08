# TODO.md — Mehta Hospital · Hospital Companion

## Active Engineering Checklist (`Context → Direction → Execution → Outcome → Growth`)

- [x] **1. Clover Infrastructure & Repo Initialization**
  - [x] Scale `Qwen4-35B-A3B-HG4` across all 4× RTX 3090 GPUs (`:8791`, `:8792`, `:8793`, `:8797`) with deterministic request clubbing & parallel batch fanout (`clover_lb_8790.py`) + co-resident `vision_encoder.hg8` (`:8794`).
  - [x] Wire automatic `Clover Ready / Server Busy / Server Offline` status into Clover AI Studio (`PR #64`).
  - [x] Create public repository `santhoshsathish94/mehta-hospital` with `AGENTS.md`, `CONTEXT.md`, and `TODO.md`.

- [ ] **2. 4-GPU `Qwen4` + `vision_encoder.hg8` Multi-Agent Engineering & Real Document Vision Extraction**
  - [ ] Generate realistic scanned hospital documents (handwritten-style SVG/PNG clinical assessment forms, CBC/CRP lab sheets, prescriptions, cardiology echo notes, discharge summaries) + inspect `Mehta Hospital Companion Infographic.png` through `vision_encoder.hg8` (`:8794`).
  - [ ] Run parallel & clubbed 4-GPU `Qwen4-35B` multi-agent batches (`:8790/v1/chat/completions/batch`) to extract source-traceable clinical summaries/facts and synthesize module specifications while capturing full telemetry in `telemetry/clover_engineering_metrics.json`.

- [ ] **3. Local On-Prem Backend & Dual-SQLite Data Layer (`backend/server.py` & `backend/seed_data.py`)**
  - [ ] Build `existing_hms.sqlite3` strictly read-only connector (`mode=ro` + `PRAGMA query_only = ON`) with 6 realistic Dr. Mehta's Hospitals patients (`MH-014825` Aarav Subramanian + 5 multi-specialty patients across Chetpet & Velappanchavadi).
  - [ ] Build `companion.sqlite3` storing immutable scanned document metadata (`SHA-256`), source-traceable `extracted_facts` (`original_ai_value` + `current_value` + `review_status`), and append-only `audit_history`.
  - [ ] Implement REST endpoints for patient list/detail, HMS sync check, scan/upload intake (online AI extraction via Clover 4-GPU Qwen4 OR offline queue fallback), fact confirmation/correction, document type re-classification, wrong-patient re-linking, and live AI service mode (`online` / `busy` / `offline`).

- [ ] **4. Apple-Simple Clinical UI + Stakeholder Explainer (`docs/` & served at `/`)**
  - [ ] Apply official `mehtahospital.com` color palette (`#3072C9`, `#00AFD0`, `#278522`, `#89C53F`, `#F6F9FB`, `#CE2029`) with calm whitespace and clear words + purposeful SVG symbols.
  - [ ] Build Role Switcher (`Doctor`, `Nurse & Medical Records`, `Registration`, `IT / Admin`) demonstrating zero extra work for each staff role.
  - [ ] Build Unified Patient View (`Clinical Summary`, `Documents (12)`, `Observation & Lab Timeline`, `Audit & Correction History`) with side-by-side **Original Scanned Document Drawer** highlighting exact page & region (`↗ Page`).
  - [ ] Build Live Scan/Upload workflow + Uncertain/Mis-linked Review Queue + **`AI Service: Online | Busy | Offline`** resilience bar (works both with local `python backend/server.py` AND statically on GitHub Pages!).
  - [ ] Build **`How It Works & 7-Step Pilot`** tab covering all 10 sections of the Mehta Hospital Companion specification.

- [ ] **5. Automated Tests + Built-In Browser Playwright Verification**
  - [ ] Write `tests/test_hospital_companion.py` verifying read-only HMS enforcement, SHA-256 preservation, `AI Extracted · Needs Review` vs human-verified states, immutable correction history, wrong-patient re-linking, and 100% offline operation.
  - [ ] Inspect every screen, role view, document viewer, edit/re-link modal, offline toggle, and Explainer tab in the built-in browser via Playwright and fix any visual or UX issues.

- [ ] **6. Claude Opus 5.5 Final QA Sign-Off & Public GitHub Release**
  - [ ] Run **Claude Opus 5.5** (`claude-opus-5.5`) comprehensive code, UX, clinical-safety boundary, and 10-section specification QA audit.
  - [ ] Fix every QA finding, re-run tests, push to `https://github.com/santhoshsathish94/mehta-hospital`, enable GitHub Pages, and report complete telemetry.
