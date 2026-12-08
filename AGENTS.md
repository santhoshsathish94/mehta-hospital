# AGENTS.md — Mehta Hospital · Hospital Companion

> **Governing Cycle:** 5-Stage Engineering Discipline (`Context → Direction → Execution → Outcome → Growth`) & Radical Simplicity (`only use something if it is really needed`).
>
> **Core Architectural Law:** AI is a **strictly optional, model-agnostic, hot-swappable layer**. Even with `AI_PROVIDER=none` (zero AI installed), Hospital Companion operates smoothly as a complete patient-information and clinical-document system. Document-understanding models are selected from empirical capability benchmarks (`MODEL_SELECTION_RESEARCH.md`) and replaced via configuration without database migrations or UI changes.

---

## 1. Mission & Non-Negotiable Principles

**Hospital Companion** is a calm, non-disruptive local supporting layer for **Dr. Mehta's Hospitals** (`Chetpet` & `Velappanchavadi` campuses).

1. **Support, Never Replace:** Never replace the existing Hospital Management System (HMS), registration procedure, paper forms, or clinical responsibilities.
2. **Strictly Read-Only HMS Boundary:** `existing_hms.sqlite3` is opened strictly read-only (`mode=ro` + `PRAGMA query_only = ON`). Zero writes, zero duplicate patient registration, zero automatic mutations to hospital records.
3. **Preserve Every Original Source:** Every scanned or uploaded document (`Initial Assessment`, `Doctor's Note`, `Prescription`, `Laboratory Report`, `Investigation Report`, `Discharge Summary`) preserves its immutable original file and `SHA-256` digest.
4. **Source-Traceable AI Understanding (Never Clinical Authority):**
   - Every AI-extracted item carries an explicit **`AI Extracted · Needs Review`** status until a clinician or medical records reviewer confirms or corrects it.
   - Every extracted fact links back to its **exact source document, page number, and region**.
   - Human confirmations, value edits, classification fixes, and wrong-patient re-links preserve **both the original AI extraction and the full immutable correction history** (`actor`, `timestamp`, `before → after`).
   - AI **never** diagnoses patients, prescribes treatment, or alters original medical records.
5. **100% Functional Without Cloud or AI:** Runs locally on hospital-controlled infrastructure. When the AI service is `Offline` or `Busy`, patient lookup, HMS status, document scanning/upload, viewing, manual classification, and wrong-patient re-linking continue working 100%, queuing pending scans cleanly until AI resumes.
6. **Visual & Interaction Ethos:**
   - **Color Theme:** Official `mehtahospital.com` palette (`#3072C9` Mehta Blue, `#00AFD0` Cyan, `#DEF2FF` Sky Tint, `#278522` & `#89C53F` Mehta Leaf Green, `#F6F9FB` / `#FFFFFF` calm clinical surfaces, `#CE2029` clinical alert).
   - **Apple Simplicity + Clinical Clarity:** Use **clear words** where clinical certainty matters (`Admitted`, `HMS Read-Only`, `AI Extracted · Needs Review`, `Verified`, `Confirm`, `Correct`, `Re-link Patient`) and **clean SVG symbols** where rapid visual scanning helps (`↗` open source page, status dots, document badges). Never use emoji substitutes for brand or clinical controls.

---

## 2.5Stage Engineering Cycle Rules

1. **Context:** Read master `CONTEXT.md` / `TODO.md` plus the feature folder's `CONTEXT.md` / `TODO.md` before modifying code or schemas.
2. **Direction:** Enforce strict one-way import boundaries (`hms_readonly` and `document_management` never import `ai_understanding`). Keep schemas minimal: read-only `existing_hms.sqlite3` and local `companion.sqlite3`.
3. **Execution:** Develop each feature in its own isolated Git worktree and feature branch (`feat/hms-readonly`, `feat/document-management`, `feat/patient-companion-ui`, and `feat/ai-understanding` merged last).
4. **Outcome:** Validate with automated `pytest` (including `AI_PROVIDER=none` with `ai_understanding` import-blocked!), browser visual verification, and independent QA sign-off.
5. **Growth:** Evaluate new open-weights OCR/document-AI models via the 5-metric hospital bake-off in `MODEL_SELECTION_RESEARCH.md` before promoting via `companion.toml`.
