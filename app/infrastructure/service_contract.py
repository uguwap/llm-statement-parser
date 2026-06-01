from __future__ import annotations

from app.infrastructure.run_logs import RunLogs

SERVICE_CONTRACT_VERSION = "1.1"

SERVICE_CONTRACT_TEXT = f"""local-llm-statement-parser — service contract v{SERVICE_CONTRACT_VERSION}

MISSION
  Universal scan/PDF → Excel for excel-statement-parser.
  Success = correct operations, not "file completed".

PRIORITY (highest first)
  1. Operation integrity: date, debit/credit side, amount, purpose
  2. Completeness: no silent dropped rows from PDF
  3. Empty field > invented amount or wrong side
  4. Speed and convenience

PIPELINE LAYERS (each layer has one job)
  extract   pdf_source.py          text layer or OCR; no invented text
  detect    formats/*              layout signals only; not filename
  structure formats/*              one block = one operation; regex first
  normalize llm (optional)         movement: sums+text; settlement: purpose only
  reconcile reconcile_*            debit/credit from raw OCR block wins (movement)
  verify    post_run_verify        PASS/WARN/FAIL after Excel
  excel     excel_builder.py       legacy contract; all operations out

ANTI-PATTERNS (hard stop)
  - Hardcode for one PDF path or client name
  - Amounts not present in source_lines.txt / OCR block
  - Merge multiple operations into one row for convenience
  - LLM as primary extractor when a format parser exists

VERIFICATION
  - Visual sample vs PDF
  - cli probe → source_lines.txt before LLM
  - cli parse → output xlsx + logs/run_*
  - pytest on layout class; etalon scripts for reference PDFs

EXTENSION
  New bank/layout → app/formats/<name>.py + docs/formats/*.md + detect_*.
  Do not extend T-Bank module for unrelated banks.

See docs/SERVICE_PRINCIPLES.md for full text.
"""


def write_service_contract(logs: RunLogs) -> None:
    logs.write_text("service_contract.txt", SERVICE_CONTRACT_TEXT)
