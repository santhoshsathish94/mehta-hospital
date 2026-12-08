# 4-Rung Component, Library & Document-AI Selection Guide

> **Core Engineering Principle:** Do not throw a heavy AI model at work that a deterministic `0B` library, protocol, or classical component solves faster, cheaper, and with zero hallucination. Hospital Companion uses a **4-Rung Component Ladder** so AI remains strictly **optional (`AI_PROVIDER=off`)**, lightweight on local hospital hardware, and **1-line replaceable** (`companion.toml`) whenever stronger components or open-weights models emerge.

---

## 1. The 4-Rung Component Ladder (Deterministic Libraries First, AI Last)

| Rung | Default | Hospital Task | Selected Library / Component (Permissive License) | Why It Replaces or Precedes AI |
|---|---|---|---|---|
| **Rung 0 — `0B` Deterministic Core** | **ALWAYS ON** | HMS sync, patient linking, born-digital PDFs/SVGs, ruled lab tables, search, viewing | • `sqlite3 mode=ro` + `PRAGMA query_only=ON` / `SQLAlchemy Core` (MIT) / `python-hl7` + `hl7apy` (BSD/MIT) / `fhir.resources` (BSD)<br>• Contextual Patient-Page scan + `zxing-cpp` (Apache-2.0) Code-128/QR UHID stickers + `MH-\d{6}` regex<br>• `pypdfium2` (Apache-2.0) + native SVG/PDF text & exact bounding boxes (avoids AGPL `PyMuPDF`)<br>• **Stdlib `SQLite FTS5`** (`bm25` + `trigram` / `unicode61`) — *replaces Vector DB / RAG stacks*<br>• `PDF.js` core (Apache-2.0) + pixel-mapped SVG highlight overlay | **`0` parameters, `0` hallucinations, `<2 ms` CPU.** Born-digital NABL pathology PDFs and barcoded UHID stickers already contain exact text, coordinates, and mod-103 / Reed-Solomon checksums. |
| **Rung 1 — Classical CPU CV & OCR** | **ON (CPU)** | Printed paper scans without a digital text layer | • `OpenCV` (Apache-2.0) + `Pillow` (HPND): deskew, CLAHE contrast, HSV stamp isolation<br>• **`RapidOCR`** (`onnxruntime` PP-OCRv4/v5, Apache-2.0, `~15–45 MB` CPU, zero GPU)<br>• `Tesseract 5` (Apache-2.0) fallback · `Docling` (MIT) optional table structure *(excludes GPL/restricted `Surya`/`Marker`)* | Runs on any hospital PC with zero GPU, producing real measured pixel boxes (`coordinate_source = 'ocr_line'`). Escalates to Rung 2 **only** when confidence `< 0.80` or handwritten. |
| **Rung 2 — Optional Specialist OCR-VLM** | **OPT-IN (Pilot Step 5+)** | Handwritten doctors' notes, cursive prescriptions, degraded camera scans | • **`PaddleOCR-VL-1.6 (0.9B)`** (Apache-2.0) or **`GLM-OCR (0.9B)`** (MIT) or **`LightOnOCR-3-4B`** via local `openai_compat` endpoint (or compact 4-bit Hadamard-rotated local C11/ONNX runtimes without heavy framework bloat) | Selected by **5-metric hospital bake-off** and swapped via 1 line in `companion.toml`. Must cite Rung 0/1 `line_ids` and pass `>= 0.90` text-match gate (`never draw a guessed box`). |
| **Rung 3 — Optional Cited Summary** | **OPT-IN (Pilot Step 5+)** | Concise cross-document clinical summary | Compact local `openai_compat` model operating **only over already-extracted, source-cited facts** | Strictly non-diagnostic (zero `mg/kg` dosing or CDSCO clinical decisions); every AI item stays badged `AI Extracted · Needs Review`. |

---

## 2. Six Systems Principles Applied to Local Hospital Hardware

1. **Memory Bandwidth Over Raw FLOPs:** Local hospital workstations are memory-bandwidth bound. Compact specialist models (`0.9B–4B`) and 4-bit Hadamard-rotated outlier-preserving quantization cut DRAM traffic `4×` without needing multi-GPU servers.
2. **`T=0` Deterministic Dedup Cache:** Document extraction runs at `temperature = 0.0`. Hospital Companion computes `SHA-256(doc_id + page_no + page_sha256 + model_id + model_version)` so duplicate uploads or re-inspections hit an instant cache (`clubbed_hit`) instead of re-running inference.
3. **Simple FIFO Queue for Local Scans:** Ward scan volume is steady rather than burst-cloud scale; a durable SQLite FIFO queue (`ai_pending_queue`) cleanly absorbs scans when AI is `Busy` or `Offline`.
4. **Lean Localhost IPC:** Zero-AI mode uses pure Python stdlib with zero external daemons.
5. **Computed `0B` Specialists First:** HMS sync, barcode decoding, born-digital PDF/SVG parsing, verbatim printed reference-range echoing (`[H]`/`[L]` only when printed on the source sheet), and `SQLite FTS5` search use `0` neural parameters. *(Per CDSCO medical-device boundaries, Companion never calculates medication doses or clinical decisions.)*
6. **Human Steering & DPDP Act 2023 Compliance:** Every AI item starts as `AI Extracted · Needs Review`; clinician `Confirm` / `Edit Value` and MRD `Reclassify` / `Re-link` preserve `original_ai_value` + append-only `audit_history`. Corrections feed only de-identified local bake-off regression sets — never automatic weight training on live patient records.

---

## 3. Mandatory 5-Metric Hospital Bake-Off & `rung_terminated` Telemetry

Every processed document records `rung_terminated` (`rung0_native` | `rung1_rapidocr` | `rung2_vlm`) in `extraction_runs` so Pilot Step 7 measures the **exact share of hospital pages solved deterministically without AI**. Before replacing any Rung 1/2 component in `companion.toml`, evaluate on 50–100 de-identified Mehta pages across:
1. **Numeric & Unit Exact-Match (`>= 98%`)** on lab values, units, and printed ranges.
2. **Coordinate Gate Pass Rate (`100%` enforced)** (`>= 0.90` text match against measured Rung 0/1 line boxes).
3. **Zero Unstated Clinical Inference (`0` diagnostic, flag, or dosing hallucinations).**
4. **Handwriting Abstention Calibration** (low-confidence cursive routes to `Needs Staff Review`).
5. **Local Latency & RAM/VRAM Footprint** on the hospital's actual server.
