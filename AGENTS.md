# AGENTS.md — Mehta Hospital · Hospital Companion

> **Governing Framework:** Clover 5-Stage System Cycle (`Context → Direction → Execution → Outcome → Growth`) & Radical Simplicity Blueprint (`only use something if it is really needed`).
>
> **3-Role Engineering Constellation:**
> - **Lead Architect & Integrator:** Frontier Brain (Copilot)
> - **Core Multi-Agent Engineer:** Clover `Qwen4-35B-A3B-HG4` across **4× RTX 3090 GPUs** (`:8791`, `:8792`, `:8793`, `:8797` via `:8790/v1/chat/completions/batch` clubbing & sharding) + Native `vision_encoder.hg8` (`:8794`)
> - **Final QA Sign-Off:** Claude Opus 5.5 (`claude-opus-5.5`)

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
   - **Color Theme:** Official `mehtahospital.com` palette (`#3072C9` Mehta Blue, `#00AFD0` Cyan, `#DEF2FF` Sky Tint, `#278522` & `#89C53F` Mehta Clover Green, `#F6F9FB` / `#FFFFFF` calm clinical surfaces, `#CE2029` clinical alert).
   - **Apple Simplicity + Clinical Clarity:** Use **clear words** where clinical certainty matters (`Admitted`, `HMS Read-Only`, `AI Extracted · Needs Review`, `Verified`, `Confirm`, `Correct`, `Re-link Patient`) and **clean SVG symbols** where rapid visual scanning helps (`↗` open source page, status dots, document badges). Never use emoji substitutes for brand or clinical controls.

---

## 2. Clover 5-Stage Cycle Rules

1. **Context:** Read `CONTEXT.md` and `TODO.md` before modifying code or data schemas.
2. **Direction:** Keep data structures minimal — one read-only HMS database (`existing_hms.sqlite3`), one local Companion SQLite database (`companion.sqlite3`), and one pure-Python/zero-bloat HTTP + static bundle (`server.py` + `web/`) that also runs stand-alone on GitHub Pages with identical temporary clinical data.
3. **Execution:** Batch independent engineering and document-extraction workloads across all 4 `Qwen4` GPUs using deterministic clubbing and parallel sharding; record full telemetry (`tok/s`, GPU workers used, clubbed hits, `L0_in` vision tokens, cycles/retries).
4. **Outcome:** Validate with automated `pytest` invariants, Playwright visual inspection in the built-in browser, and **Claude Opus 5.5** Final QA Sign-Off.
5. **Growth:** Capture telemetry and pilot rollout learnings in `telemetry/clover_engineering_metrics.json`.
