# Feature Context — `ai_understanding` (Part C: Source-Traceable AI Understanding & Offline Queue)

> **Parent Master Context:** [`../../CONTEXT.md`](../../CONTEXT.md) · **Feature Branch:** `feat/ai-understanding` (Optional Plug-In — Merged Last)

## 1. Feature Responsibility
Read printed text, handwriting, tables, and form fields from scanned hospital documents to assemble an organised, source-traceable **Patient Summary** and **Extracted Clinical Facts** — while strictly respecting clinical boundaries and degrading gracefully when AI is `Busy` or `Offline`.

## 2. Hard Clinical & Provenance Invariants
1. **Explicit Unreviewed Provenance (Section 3C):** Every AI-extracted fact starts as `review_status = "ai_unreviewed"` (`AI Extracted · Needs Review`). It never masquerades as a clinician-verified record.
2. **Verified Source Traceability (`cite line_ids`, Never Guess Coordinates):** Every extracted fact cites measured `line_ids` from the page layout/OCR layer and passes a `>= 0.90` normalized text-match gate (`coordinate_source = 'ocr_line' | 'pdf_text' | 'vlm_grounded'`). If unverified, `source_region_px` is `NULL` (`coordinate_source = 'none'`, page link only — never draw a guessed box).
3. **Model-Agnostic Provenance (`extraction_runs`):** Every run records `provider`, `model_id`, `model_version`, and `config_sha256` (`MODEL_SELECTION_RESEARCH.md`), allowing instant model swaps via `companion.toml` with zero database migration.
4. **Human Review Preserves Original Extraction (Section 5):**
   - `confirm_fact(fact_id, reviewer)` → sets `review_status = "human_confirmed"`, keeps `original_ai_value`.
   - `correct_fact(fact_id, new_value, reviewer, note)` → updates `value = new_value`, sets `review_status = "human_corrected"`, **never overwrites `original_ai_value`**, and appends `before → after` to `audit_history`.
4. **Strict Non-Diagnostic Guardrail (Section 3C):** AI extracts and organises stated observations, labs, medications, and history only — it **never** generates new diagnoses, clinical orders, or treatment recommendations.
5. **100% Graceful Offline / Busy Operation (Section 7):**
   - Modes: `online` (configured local/on-prem `DocumentUnderstandingProvider`), `busy` (queued while local model worker is saturated), `offline` (AI service unreachable), plus `disabled` (`AI_PROVIDER=none`, where AI chrome is cleanly omitted).
   - When `offline`, new document scans succeed immediately with `ai_status = "queued_offline"`, and `process_offline_queue()` extracts them cleanly once AI returns `online`.

## 4. Owned Files in This Folder
- `CONTEXT.md` — Provenance, non-diagnostic guardrail, and offline-queue rules
- `TODO.md` — Feature checklist
- `ai_extractor.py` — Hot-swappable `DocumentUnderstandingProvider` (`none` | `verified_layout_ocr` | `openai_compat`), `extraction_runs` provenance table, line-ID coordinate verification gate, non-diagnostic sanitizer, human review/correction API, and offline replay queue
