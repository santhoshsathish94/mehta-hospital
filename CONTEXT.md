# CONTEXT.md — Mehta Hospital · Hospital Companion

## 1. System Overview & Problem Statement
At **Dr. Mehta's Hospitals** (`Chetpet` & `Velappanchavadi`), a patient's information currently lives across two worlds:
- **Existing Hospital Software (HMS):** Registration (`UHID` / `MH-*`), encounter & admission status, ward/bed assignment, consulting doctor, operational metadata.
- **Paper & Uploaded Clinical Records:** Handwritten initial assessment sheets, OP/IP doctors' progress notes, medication prescriptions, pathology/biochemistry laboratory reports, radiology/echo investigation reports, and discharge summaries.

**Hospital Companion** connects both into **one calm, organised Patient View** without changing how registration desks, nurses, medical records staff, or doctors already work.

---

## 2. Repository Hierarchy (Master vs. Isolated Feature Folders & Branches)
- **Repository Root (Master):** [`AGENTS.md`](./AGENTS.md), [`CONTEXT.md`](./CONTEXT.md), [`TODO.md`](./TODO.md), [`MODEL_SELECTION_RESEARCH.md`](./MODEL_SELECTION_RESEARCH.md), and [`companion.toml`](./companion.toml).
- **Per-Feature Folders (Each Developed in Its Own Isolated Git Worktree & Branch):**
  1. [`features/hms_readonly/`](./features/hms_readonly/) ([`CONTEXT.md`](./features/hms_readonly/CONTEXT.md) · [`TODO.md`](./features/hms_readonly/TODO.md) · `feat/hms-readonly`) — **Part A:** Strictly read-only HMS SQLite connector (`mode=ro` + `PRAGMA query_only=ON`).
  2. [`features/document_management/`](./features/document_management/) ([`CONTEXT.md`](./features/document_management/CONTEXT.md) · [`TODO.md`](./features/document_management/TODO.md) · `feat/document-management`) — **Part B:** Zero-AI-dependency document intake, immutable `SHA-256` preservation, patient-page contextual linking, deterministic `MH-\d{6}` mismatch guard, 1-click doc-type tagging, and wrong-patient re-linking.
  3. [`features/patient_companion_ui/`](./features/patient_companion_ui/) ([`CONTEXT.md`](./features/patient_companion_ui/CONTEXT.md) · [`TODO.md`](./features/patient_companion_ui/TODO.md) · `feat/patient-companion-ui`) — **Unified Workspace & Pilot Guide:** Works 100% smoothly with `AI_PROVIDER=none` (Steps 1–4) and seamlessly illuminates AI provenance when an AI provider is enabled (Step 5+).
  4. [`features/ai_understanding/`](./features/ai_understanding/) ([`CONTEXT.md`](./features/ai_understanding/CONTEXT.md) · [`TODO.md`](./features/ai_understanding/TODO.md) · `feat/ai-understanding`, **merged last**) — **Part C (Optional Plug-In):** Model-agnostic `DocumentUnderstandingProvider` (`none` | `verified_layout_ocr` | `openai_compat`), `extraction_runs` model-version provenance, verified line-box coordinates (`cite line_ids`), human review/correction preservation, and offline replay queue.

---

## 3. Architecture & Strict Import Firewall

```
shared/ (config.py, db.py — stdlib only, zero AI concepts)
  ▲                 ▲                     ▲
  │                 │                     │
hms_readonly   document_management   ai_understanding (OPTIONAL PLUG-IN)
(zero AI)      (zero AI columns;     (extraction_runs + extracted_facts joined
                immutable SHA-256)    to patient via documents.patient_id;
                                      verified line_ids boxes only)
```

- **`documents` owns zero AI columns.** `extracted_facts` joins to a patient purely via `documents.patient_id` (`source_doc_id` FK). Re-linking a misfiled document updates `documents.patient_id` + `audit_history` without touching AI tables.
- **`AI_PROVIDER=none` is first-class.** When unconfigured, AI UI chrome is cleanly absent (no broken/offline red banners). When configured (`verified_layout_ocr` or `openai_compat`), runtime health transitions cleanly across `Online`, `Busy`, and `Offline (Auto-Queue & Replay)`.

---

## 4. Official `mehtahospital.com` Brand Palette & Words-vs-Symbols Rule
- `--mehta-blue`: `#3072C9` · `--mehta-cyan`: `#00AFD0` · `--mehta-sky`: `#DEF2FF`
- `--mehta-green`: `#278522` · `--mehta-leaf`: `#89C53F` · `--mehta-mint`: `#F4FCFA`
- `--mehta-alert`: `#CE2029` · `--surface-bg`: `#F6F9FB` · `--surface-card`: `#FFFFFF` · `--ink`: `#142132` · `--muted`: `#54595F`
- **Words where clinical clarity matters:** `Admitted`, `HMS Read-Only`, `AI Extracted · Needs Review`, `Verified`, `Corrected · History Saved`, `Confirm`, `Edit Value`, `Re-link Patient`, `Scan / Upload Document`.
- **Crisp SVG symbols where instant scanning helps:** status dots, lock icon on HMS fields, `↗ Page N` verified source-region jump, document-type glyphs, allergy alert triangle.

---

## 5. Temporary Clinical & HMS Dataset (6 Realistic Patients)
1. **`MH-014825` — Aarav Subramanian (7y M · Pediatric · Bed `B-12` · `Dr. Kumar` · `Admitted` · `12` documents, including 1 mismatched batch lab slip flagged for 1-click re-link to `MH-014902`)**
2. **`MH-014902` — Lakshmi Narayanan (62y F · Cardiology Step-Down · Bed `C-04` · `Dr. Meenakshi Sundaram` · `Admitted`)**
3. **`MH-014940` — Kavya Raghavan (29y F · Obstetrics & Gynecology · Bed `M-08` · `Dr. Priya Venkatesh` · `Admitted`)**
4. **`MH-014788` — Baby of Divya Karthik (14d M · Level-III NICU · Warmer `N-03` · `Dr. Senthil Nathan` · `Admitted`)**
5. **`MH-014611` — Sundararajan V. (54y M · Orthopedics · `Discharged` · `Dr. Arvind Rajagopal` · Chetpet)**
6. **`MH-015004` — Ananya Krishnan (4y F · Pediatric OP · `OP Consultation` · `Dr. Kumar` · Velappanchavadi)**
