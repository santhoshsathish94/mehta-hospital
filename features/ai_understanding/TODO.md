# Feature TODO — `ai_understanding` (Part C: Source-Traceable AI Understanding & Offline Queue)

- [ ] **1. Live 4-GPU Clover Vision + Extraction Pipeline (`ai_extractor.py`)**
  - [ ] Run real `vision_encoder.hg8` (`:8794`) + 4-GPU `Qwen4-35B` batch extraction (`:8790/v1/chat/completions/batch`) over generated clinical scans and `Mehta Hospital Companion Infographic.png`, recording full telemetry.
  - [ ] Enforce non-diagnostic output schema (`category`, `label`, `value`, `unit`, `observed_at`, `source_page`, `source_region`, `source_excerpt`, `confidence`).
- [ ] **2. Human Review & Immutable Audit Trail**
  - [ ] Implement `confirm_fact(...)` and `correct_fact(...)` preserving `original_ai_value` + `audit_history`.
- [ ] **3. Offline Resilience & Resume Queue**
  - [ ] Implement `set_ai_mode("online" | "busy" | "offline")`, offline scan queuing (`queued_offline`), and `process_offline_queue()` when AI returns online.
- [ ] **4. Feature Verification**
  - [ ] Verify badge states, source traceability coordinates, `original_ai_value` retention on edit, and offline -> online queue replay in `tests/test_hospital_companion.py`.
