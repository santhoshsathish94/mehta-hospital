# Feature Context — `ai_understanding` (Part C: Source-Traceable AI Understanding & Offline Queue)

> **Parent Master Context:** [`../../CONTEXT.md`](../../CONTEXT.md) · **Assigned Clover Engineer Slot:** `GPU 2` (`:8793` `Qwen4-35B` + `:8794` `vision_encoder.hg8`)

## 1. Feature Responsibility
Read printed text, handwriting, tables, and form fields from scanned hospital documents to assemble an organised, source-traceable **Patient Summary** and **Extracted Clinical Facts** — while strictly respecting clinical boundaries and degrading gracefully when AI is `Busy` or `Offline`.

## 2. Hard Clinical & Provenance Invariants
1. **Explicit Unreviewed Provenance (Section 3C):** Every AI-extracted fact starts as `review_status = "ai_unreviewed"` (`AI Extracted · Needs Review`). It never masquerades as a clinician-verified record.
2. **Exact Source Traceability (Section 5):** Every extracted fact stores `source_doc_id`, `source_page`, `source_region` (`x, y, w, h` percentage box on the scanned page), and `source_excerpt`.
3. **Human Review Preserves Original Extraction (Section 5):**
   - `confirm_fact(fact_id, reviewer)` → sets `review_status = "human_confirmed"`, keeps `original_ai_value`.
   - `correct_fact(fact_id, new_value, reviewer, note)` → updates `value = new_value`, sets `review_status = "human_corrected"`, **never overwrites `original_ai_value`**, and appends `before → after` to `audit_history`.
4. **Strict Non-Diagnostic Guardrail (Section 3C):** AI extracts and organises stated observations, labs, medications, and history only — it **never** generates new diagnoses, clinical orders, or treatment recommendations.
5. **100% Graceful Offline / Busy Operation (Section 7):**
   - Modes: `online` (live Clover 4-GPU `Qwen4` + `vision_encoder.hg8` or deterministic local extractor), `busy` (queued with live GPU load visibility), `offline` (AI completely unavailable).
   - When `offline`, new document scans succeed immediately with `ai_status = "queued_offline"`, and `process_offline_queue()` extracts them cleanly once AI returns `online`.

## 4. Owned Files in This Folder
- `CONTEXT.md` — Provenance, non-diagnostic guardrail, and offline-queue rules
- `TODO.md` — Feature checklist
- `ai_extractor.py` — Live Clover 4-GPU `Qwen4` + `vision_encoder.hg8` connector, deterministic local fallback extractor, non-diagnostic sanitizer, fact review/correction API, and offline queue processor
