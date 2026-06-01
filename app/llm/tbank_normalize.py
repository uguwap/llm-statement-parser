from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

from app.data_normalizer import normalize_operation
from app.formats.tbank_movement_ocr import (
    group_tbank_operation_blocks,
    parse_single_block,
    parse_tbank_operations_from_lines,
)
from app.llm_client import LlmClient
from app.models import StatementOperation
from app.prompts import TBANK_NORMALIZE_SYSTEM
from app.run_logs import RunLogs


def normalize_blocks_with_llm(
    client: LlmClient,
    blocks: list[str],
    logs: RunLogs | None,
    batch_size: int,
    max_workers: int,
) -> tuple[list[StatementOperation], int]:
    if not blocks:
        return [], 0
    batches: list[list[str]] = []
    for start in range(0, len(blocks), batch_size):
        batches.append(blocks[start : start + batch_size])

    operations: list[StatementOperation] = []
    fallback_batches = 0
    workers = max(1, min(max_workers, len(batches)))

    def process_batch(batch_index: int, chunk: list[str]) -> tuple[int, list[StatementOperation], bool]:
        user_text = format_blocks_for_llm(chunk)
        payload = client.normalize_tbank_blocks(user_text, batch_index)
        if payload and isinstance(payload.get("operations"), list):
            parsed: list[StatementOperation] = []
            for item_index, item in enumerate(payload["operations"]):
                if not isinstance(item, dict):
                    continue
                block = chunk[item_index] if item_index < len(chunk) else ""
                op = reconcile_operation_with_ocr_block(block, normalize_operation(item))
                if op.debit_amount not in ("0", "0.00") or op.credit_amount not in ("0", "0.00"):
                    parsed.append(op)
            if parsed:
                return batch_index, parsed, False
        fallback_lines = [f"Строка {index + 1}: {block}" for index, block in enumerate(chunk)]
        return batch_index, parse_tbank_operations_from_lines(fallback_lines), True

    results: dict[int, tuple[list[StatementOperation], bool]] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(process_batch, index + 1, chunk)
            for index, chunk in enumerate(batches)
        ]
        for future in as_completed(futures):
            batch_index, batch_ops, used_fallback = future.result()
            results[batch_index] = (batch_ops, used_fallback)

    for batch_index in sorted(results):
        batch_ops, used_fallback = results[batch_index]
        operations.extend(batch_ops)
        if used_fallback:
            fallback_batches += 1
        if logs:
            logs.write_text(
                f"normalize/batch_{batch_index:04d}_count.txt",
                f"operations={len(batch_ops)} fallback={used_fallback}\n",
            )

    return operations, fallback_batches


def format_blocks_for_llm(blocks: list[str]) -> str:
    parts: list[str] = []
    for index, block in enumerate(blocks, start=1):
        parts.append(f"=== Операция {index} (сырой OCR, может быть несколько строк) ===")
        parts.append(block)
    return "\n".join(parts)


def load_normalize_batch_size() -> int:
    return int(os.environ.get("TBANK_LLM_NORMALIZE_BATCH_SIZE", "6"))


def reconcile_operation_with_ocr_block(
    block: str,
    operation: StatementOperation,
) -> StatementOperation:
    source = parse_single_block(block)
    if source is None:
        return operation
    if source.debit_amount not in ("0", "0.00") or source.credit_amount not in ("0", "0.00"):
        operation.debit_amount = source.debit_amount
        operation.credit_amount = source.credit_amount
    if not operation.document_operation_date:
        operation.document_operation_date = source.document_operation_date
    return operation
