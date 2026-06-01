from __future__ import annotations

import json
from dataclasses import replace

from app.core.models import StatementOperation
from app.generic_cascade.prompts import CRITIC_REPAIR_SYSTEM
from app.generic_cascade.samples import build_classify_sample
from app.infrastructure.run_logs import RunLogs
from app.llm.client import LlmClient


def critic_repair(
    client: LlmClient,
    operations: list[StatementOperation],
    issues: list[str],
    source_lines: list[str],
    logs: RunLogs | None,
) -> list[StatementOperation]:
    if not operations or not issues:
        return operations
    payload_input = {
        "issues": issues[:15],
        "operations": [
            {
                "index": index,
                "document_operation_date": op.document_operation_date,
                "debit_amount": op.debit_amount,
                "credit_amount": op.credit_amount,
                "ocr_purpose": op.payment_purpose,
            }
            for index, op in enumerate(operations, start=1)
        ],
        "ocr_sample": build_classify_sample(source_lines, 80),
    }
    payload = client.request_json(
        scope="cascade_critic",
        batch_index=0,
        attempt_label="cascade_critic_01",
        system_prompt=CRITIC_REPAIR_SYSTEM,
        user_text=json.dumps(payload_input, ensure_ascii=False, indent=2),
    )
    if not payload:
        return operations
    items = payload.get("operations")
    if not isinstance(items, list):
        return operations
    by_index: dict[int, StatementOperation] = {
        index: op for index, op in enumerate(operations, start=1)
    }
    for item in items:
        if not isinstance(item, dict):
            continue
        index_raw = item.get("index")
        if not isinstance(index_raw, int) or index_raw not in by_index:
            continue
        current = by_index[index_raw]
        purpose = item.get("payment_purpose")
        debit = item.get("debit_amount")
        credit = item.get("credit_amount")
        updated = replace(
            current,
            payment_purpose=str(purpose).strip() if isinstance(purpose, str) else current.payment_purpose,
            debit_amount=str(debit).strip() if isinstance(debit, str) else current.debit_amount,
            credit_amount=str(credit).strip() if isinstance(credit, str) else current.credit_amount,
        )
        by_index[index_raw] = updated
    if logs:
        logs.write_text("critic_repair_applied.txt", f"issues={len(issues)}\n")
    return [by_index[index] for index in sorted(by_index)]
