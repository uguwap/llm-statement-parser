from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace

from app.llm_client import LlmClient
from app.models import StatementOperation
from app.run_logs import RunLogs


def format_operations_for_purpose_llm(operations: list[StatementOperation]) -> str:
    rows: list[dict[str, object]] = []
    for index, operation in enumerate(operations, start=1):
        rows.append(
            {
                "index": index,
                "document_operation_date": operation.document_operation_date,
                "debit_amount": operation.debit_amount,
                "credit_amount": operation.credit_amount,
                "ocr_purpose": operation.payment_purpose,
            }
        )
    return json.dumps({"operations": rows}, ensure_ascii=False, indent=2)


def apply_purpose_payload(
    operations: list[StatementOperation],
    payload: dict[str, object],
) -> list[StatementOperation]:
    items = payload.get("operations")
    if not isinstance(items, list):
        return operations
    purpose_by_index: dict[int, str] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        index_raw = item.get("index")
        purpose = item.get("payment_purpose")
        if not isinstance(index_raw, int) or not isinstance(purpose, str):
            continue
        cleaned = purpose.strip()
        if len(cleaned) >= 3:
            purpose_by_index[index_raw] = cleaned
    result: list[StatementOperation] = []
    for index, operation in enumerate(operations, start=1):
        purpose = purpose_by_index.get(index, operation.payment_purpose)
        result.append(replace(operation, payment_purpose=purpose))
    return result


def normalize_settlement_purposes_with_llm(
    client: LlmClient,
    operations: list[StatementOperation],
    logs: RunLogs | None,
    batch_size: int,
    max_workers: int,
    purpose_system: str | None = None,
) -> tuple[list[StatementOperation], int]:
    if not operations:
        return [], 0
    batches: list[tuple[int, list[StatementOperation]]] = []
    for start in range(0, len(operations), batch_size):
        chunk = operations[start : start + batch_size]
        batches.append((start, chunk))

    fallback_batches = 0
    workers = max(1, min(max_workers, len(batches)))
    results: dict[int, list[StatementOperation]] = {}

    def process_batch(batch_index: int, offset: int, chunk: list[StatementOperation]) -> tuple[int, list[StatementOperation], bool]:
        user_text = format_operations_for_purpose_llm(chunk)
        payload = client.normalize_settlement_purposes(user_text, batch_index, purpose_system)
        if payload:
            merged = apply_purpose_payload(chunk, payload)
            if merged:
                return batch_index, merged, False
        return batch_index, chunk, True

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(process_batch, index + 1, offset, chunk)
            for index, (offset, chunk) in enumerate(batches)
        ]
        for future in as_completed(futures):
            batch_index, batch_ops, used_fallback = future.result()
            results[batch_index] = batch_ops
            if used_fallback:
                fallback_batches += 1
            if logs:
                logs.write_text(
                    f"settlement_purpose/batch_{batch_index:04d}.txt",
                    f"count={len(batch_ops)} fallback={used_fallback}\n",
                )

    normalized: list[StatementOperation] = []
    for batch_index in sorted(results):
        normalized.extend(results[batch_index])
    return normalized, fallback_batches
