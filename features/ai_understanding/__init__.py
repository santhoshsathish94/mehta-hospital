"""Optional, model-agnostic Document Understanding plug-in (`feat/ai-understanding`).

Merged LAST (`PR #4`) to prove Hospital Companion's core operates smoothly with zero AI.
Implements:
1. 2-method `DocumentUnderstandingProvider` protocol (`off` | `rapidocr_onnx` | `verified_layout_ocr` | `openai_compat`)
2. `extraction_runs` provenance table (`provider`, `model_id`, `model_version`, `rung_terminated`, `config_sha256`)
3. `SHA-256(page_sha256 + model_id + model_version)` `T=0` deterministic dedup cache (Myth 2 & 3)
4. Line-ID citation & `>= 0.90` normalized text-match coordinate verification gate (`never draw a guessed box`)
5. Strict non-diagnostic guardrail (zero dosing calculations or unstated diagnoses)
6. Human steering (`confirm_fact`, `correct_fact` preserving `original_ai_value` + `audit_history`)
7. Graceful `Online | Busy | Offline` FIFO queue & replay
"""
from .ai_extractor import AIUnderstandingService, create_ai_service
from .provider_protocol import DocumentUnderstandingProvider, PageInput, PageResult, ProviderInfo

__all__ = [
    "AIUnderstandingService",
    "DocumentUnderstandingProvider",
    "PageInput",
    "PageResult",
    "ProviderInfo",
    "create_ai_service",
]
