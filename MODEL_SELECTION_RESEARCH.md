# 4-Rung Component, Library, HG Engine & Model Selection Guide

> **Core Engineering Principle:** Do not throw a heavy AI model at work that a deterministic `0B` library, protocol, or classical component solves faster, cheaper, and with zero hallucination. Hospital Companion uses a **4-Rung Component Ladder**, informed by Clover Framework's **HG Engine (`HG4-16R` / `FWHT-128`)** and **6 empirically verified AI Myths** (`reproduce_hg_myths.py`), so AI remains strictly **optional (`AI_PROVIDER=off`)**, lightweight on local hospital hardware, and **1-line replaceable** whenever stronger components or models emerge.

---

## 1. The 4-Rung Component Ladder (Deterministic Libraries First, AI Last)

| Rung | Default | Hospital Task | Selected Library / Component (Permissive License) | Why It Replaces or Precedes AI |
|---|---|---|---|---|
| **Rung 0 — `0B` Deterministic Core** | **ALWAYS ON** | HMS sync, patient linking, born-digital PDFs/SVGs, ruled lab tables, search, viewing | • `sqlite3 mode=ro` + `PRAGMA query_only=ON` / `SQLAlchemy Core` (MIT) / `python-hl7` + `hl7apy` (BSD/MIT) / `fhir.resources` (BSD)<br>• Contextual Patient-Page scan + `zxing-cpp` (Apache-2.0) Code-128/QR UHID stickers + `MH-\d{6}` regex<br>• `pypdfium2` (Apache-2.0) + native SVG/PDF text & exact bounding boxes (avoids AGPL `PyMuPDF`)<br>• **Stdlib `SQLite FTS5`** (`bm25` + `trigram` / `unicode61`) — *replaces Vector DB / RAG stacks*<br>• `PDF.js` core (Apache-2.0) + pixel-mapped SVG highlight overlay | **`0` parameters, `0` hallucinations, `<2 ms` CPU.** Born-digital NABL pathology PDFs and barcoded UHID stickers already contain exact text, coordinates, and mod-103 / Reed-Solomon checksums. |
| **Rung 1 — Classical CPU CV & OCR** | **ON (CPU)** | Printed paper scans without a digital text layer | • `OpenCV` (Apache-2.0) + `Pillow` (HPND): deskew, CLAHE contrast, HSV stamp isolation<br>• **`RapidOCR`** (`onnxruntime` PP-OCRv4/v5, Apache-2.0, `~15–45 MB` CPU, zero GPU)<br>• `Tesseract 5` (Apache-2.0) fallback · `Docling` (MIT) optional table structure *(excludes GPL/restricted `Surya`/`Marker`)* | Runs on any hospital PC with zero GPU, producing real measured pixel boxes (`coordinate_source = 'ocr_line'`). Escalates to Rung 2 **only** when confidence `< 0.80` or handwritten. |
| **Rung 2 — Optional Specialist OCR-VLM** | **OPT-IN (Pilot Step 5+)** | Handwritten doctors' notes, cursive prescriptions, degraded camera scans | • **Clover `HG4-16R` + `HG8` Runtime** serving **`Qwen2.5-VL-7B-HG4`** (`~4.2 GB`, Apache-2.0, zero PyTorch bloat)<br>• **`PaddleOCR-VL-1.6 (0.9B)`** (Apache-2.0) or **`GLM-OCR (0.9B)`** (MIT) via local `openai_compat` endpoint (`HG` custom vision graph on roadmap) | Selected by **5-metric hospital bake-off** and swapped via 1 line in `companion.toml`. Must cite Rung 0/1 `line_ids` and pass `>= 0.90` text-match gate (`never draw a guessed box`). |
| **Rung 3 — Optional Cited Summary** | **OPT-IN (Pilot Step 5+)** | Concise cross-document clinical summary | Local `HG4` or `openai_compat` model operating **only over already-extracted, source-cited facts** | Strictly non-diagnostic (zero `mg/kg` dosing or CDSCO clinical decisions); every AI item stays badged `AI Extracted · Needs Review`. |

---

## 2. How Clover Framework's HG Engine & 6 AI Myths Shape Hospital Companion

1. **Myth 1 — Memory Bandwidth Beats FLOPs (`HG4-16R` `FWHT-128` Outlier Rotation):**
   - Local hospital workstations are memory-bandwidth bound. Clover's orthonormal `FWHT-128` Hadamard rotation spreads transformer outlier spikes before 4-bit grouping (`0.9989` cosine, `+7.36 dB` SQNR over naive INT4, `3.88×–4.0×` smaller weights), letting Qwen-family VLMs (`Qwen2.5-VL-7B-HG4`) run locally in `~4.2 GB` without a `6 GB` PyTorch/CUDA software stack.
2. **Myth 2 & Myth 3 — `T=0` Deterministic Clubbing / Dedup Cache:**
   - Document extraction runs at `temperature = 0.0`. Hospital Companion computes `SHA-256(page_sha256 + model_id + model_version + schema_version)` so duplicate uploads or re-inspections hit an instant deterministic cache instead of re-hauling model weights across the memory bus.
3. **Myth 4 — Lean Wire Transport (`tsock://` `4 B/tok` Ready, Stdlib Localhost Default):**
   - Core Zero-AI operation stays pure Python stdlib; high-throughput local `HG` daemons can optionally stream over `tsock://` (`49.4×` smaller than verbose JSON SSE), while v1 exposes clean `off | rapidocr_onnx | openai_compat` (`hg4_local` URL preset) configuration.
4. **Myth 5 — Computed `0B` Specialists Beat Giant Generalists (`10/10` Exact in `0.046 ms`):**
   - Rung 0 handles HMS lookups, barcode verification, born-digital PDF/SVG extraction, printed reference-range echoing (`[H]`/`[L]`), chronological vital trends, and `SQLite FTS5` search with `0` neural parameters. *(Per CDSCO medical-device safety boundaries, Companion never calculates medication doses or clinical decisions.)*
5. **Myth 6 — Human Steering (`Context → Direction → Execution → Outcome → Growth`):**
   - Unsteered AI on clinical paperwork is unsafe (`0/6` unsteered vs `5/6` human-steered at `-53%` tokens). Every AI item starts as `AI Extracted · Needs Review`; 1-click clinician/MRD `Confirm`, `Edit Value`, `Re-classify`, or `Re-link Patient` preserves `original_ai_value` + `audit_history`. Under India's **DPDP Act 2023**, corrections feed only de-identified local bake-off regression sets — never automatic weight training on live patient records.

---

## 3. Mandatory 5-Metric Hospital Bake-Off & `rung_terminated` Telemetry

Every processed document records `rung_terminated` (`rung0_native` | `rung1_rapidocr` | `rung2_vlm`) in `extraction_runs` so Pilot Step 7 measures the **exact share of hospital pages solved deterministically without AI**. Before replacing any Rung 1/2 component in `companion.toml`, evaluate on 50–100 de-identified Mehta pages across:
1. **Numeric & Unit Exact-Match (`>= 98%`)** on lab values, units, and printed ranges.
2. **Coordinate Gate Pass Rate (`100%` enforced)** (`>= 0.90` text match against measured Rung 0/1 line boxes).
3. **Zero Unstated Clinical Inference (`0` diagnostic/dosing hallucinations).**
4. **Handwriting Abstention Calibration** (low-confidence cursive routes to `Needs Staff Review`).
5. **Local Latency & RAM/VRAM Footprint** on the hospital's actual server.
