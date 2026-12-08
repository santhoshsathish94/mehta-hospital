# Research-Driven Document-AI Model Selection & Replacement Guide

> **Principle:** Hospital Companion **never** hardcodes or assumes a single AI model. AI is an **optional, hot-swappable layer** (`AI_PROVIDER=none` runs the entire hospital companion smoothly with zero AI). When AI is enabled (Pilot Step 5+), models are selected strictly from empirical document-understanding benchmarks and replaced via configuration (`companion.toml` or `AI_*` env vars) with **zero database migration** and **zero UI changes**.

---

## 1. Why General Coding/Chat Models Are the Wrong Default for Hospital Paperwork

| Requirement in Mehta Hospital | Specialist Document / OCR-VLM (`0.9B–8B`) | General Large Chat/Coding LLM (`30B+`) |
|---|---|---|
| **Printed NABL Lab Tables & Units** | Trained specifically for verbatim cell/unit/range copying | Tends to paraphrase or normalize units |
| **Source Region Coordinates (`x, y, w, h`)** | Real pixel/line bounding boxes from layout/OCR stage | Plausible-looking guessed numbers unless grounded |
| **Local Hospital Hardware Budget** | Runs on CPU or a single modest `4–16 GB` GPU | Requires `20–24+ GB` GPU VRAM |
| **Non-Diagnostic Discipline** | Copies stated text & fields without clinical speculation | Higher risk of inferring unstated clinical conclusions |

---

## 2. 2026 Open-Weights Local Model Scorecard (Ranked by Hospital Fit)

| Tier & Role | Candidate Models | Size & License | Key Benchmark Evidence (2025–2026) | Local Hardware Needed |
|---|---|---|---|---|
| **Tier 1 — Compact Layout, Lab Tables & Printed Forms (Default Local Tier)** | **`PaddleOCR-VL-1.6`** · **`GLM-OCR`** · **`MinerU2.5-Pro`** | `0.9B – 1.2B` (`Apache-2.0` / `MIT`) | Top compact models on **OmniDocBench v1.6** (tables, multi-column reports, form fields, layout bounding boxes) | CPU or single `4–8 GB` local GPU |
| **Tier 2 — Degraded Scans, Skewed Pages & Mixed Handwritten Notes** | **`Chandra 2`** · **`LightOnOCR-3-4B`** · **`olmOCR 2`** | `4B – 7B` (Open Weights) | Highest self-hosted scores on **olmOCR-Bench** (`7,010` unit tests across old scans, tables, tiny print, handwritten notes) | Single `12–16 GB` GPU (`NVIDIA L4` / `RTX 4070`) |
| **Tier 3 — Grounded High-Resolution Multimodal VLM** | **`Qwen2.5-VL-7B-Instruct`** · **`InternVL3-8B`** (or `72B/76B` server) | `7B – 76B` (`Apache-2.0`) | **`96.1%` DocVQA**, **`877/1000` OCRBench**, native dynamic-resolution tokens & absolute coordinate grounding | `16 GB` GPU (`7B`) or multi-GPU (`72B`) |
| **Tier 0 — Zero-AI Deterministic Mode (Pilot Steps 1–4)** | **`AI_PROVIDER=none`** | `0 MB` | Patient-page contextual linking + deterministic `MH-\d{6}` UHID check + native SVG/PDF text inspection | Any hospital PC / VM (CPU-only) |

---

## 3. Mandatory 5-Metric Hospital Bake-Off Before Promoting or Replacing Any Model

Before switching `AI_MODEL_ID` in production (Pilot Step 5 or future model upgrades), run `python -m features.ai_understanding.evaluate_provider` on 50–100 de-identified Mehta Hospital pages:

1. **Verbatim Lab Field Exact-Match (`>= 98%` target):** Exact value, unit, and reference flag (`[H]`/`[L]`) on NABL pathology panels.
2. **Coordinate Verification Pass Rate (`100%` gated):** Extracted `source_excerpt` must match measured line text (`>= 0.90` normalized match); unverified boxes are suppressed (`coordinate_source = 'none'`, page link only — **never draw a guessed box**).
3. **Zero Unstated Clinical Inference (`0` violations):** Must never output unstated diagnoses or treatment recommendations.
4. **Handwriting Abstention Calibration:** Low-confidence cursive spans must route to `Needs Staff Review` rather than guessing medication doses.
5. **Local Latency & Footprint:** Seconds per page within the hospital's local hardware budget.

---

## 4. Zero-Migration Model Swap Contract

Swapping from `paddleocr-vl-1.6` to `chandra-2` or any future OpenAI-compatible local VLM server (`vLLM` / `llama.cpp` / `Ollama` / `Triton`) requires changing **only environment or `companion.toml` configuration**:

```toml
[ai]
provider = "openai_compat"          # "none" | "verified_layout_demo" | "openai_compat"
model_id = "PaddleOCR-VL-1.6-0.9B"  # Replace anytime when a stronger model wins the bake-off
model_version = "2026.04"
endpoint_url = "http://127.0.0.1:8008/v1"
capabilities = ["ocr_lines", "tables", "doc_type", "handwriting"]
```

Every run writes a row in `extraction_runs(run_id, doc_id, provider, model_id, model_version, ...)` so historical extractions from older models and human-verified facts coexist cleanly forever.
