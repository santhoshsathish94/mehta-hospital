# Feature TODO — `ai_understanding` (Part C: Optional Hot-Swappable AI Layer)

- [x] **1. Swappable Provider Protocol & Model Provenance (`provider_protocol.py` & `ai_extractor.py`)**
  - [x] Implement `DocumentUnderstandingProvider` supporting `none`, `verified_layout_ocr`, and `openai_compat` (`companion.toml` 1-line model replacement).
  - [x] Create `extraction_runs` provenance table (`provider`, `model_id`, `model_version`, `config_sha256`) and `extracted_facts` joined to patients purely via `documents.patient_id`.
- [x] **2. Line-Box Grounding Gate & Non-Diagnostic Guardrail**
  - [x] Require facts to cite measured `line_ids` and pass `>= 0.90` text-match verification (`coordinate_source = 'ocr_line' | 'pdf_text' | 'vlm_grounded'`, else `NULL` region).
  - [x] Enforce strict non-diagnostic extraction (stated observations, lab values, medications, and clinical notes only).
- [x] **3. Human Review & Offline Queue Replay**
  - [x] Implement `confirm_fact(...)` and `correct_fact(...)` preserving `original_ai_value` + `audit_history`.
  - [x] Implement runtime health modes (`online` | `busy` | `offline`) and `process_offline_queue()` when AI resumes.
