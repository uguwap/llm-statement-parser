from __future__ import annotations

import json

from app.core.config import PipelineConfig
from app.core.models import StatementHeader, StatementOperation
from app.export.data_normalizer import normalize_header, normalize_operation
from app.generic_cascade.context import CascadeResult, ClassifyResult
from app.generic_cascade.prompts import CLASSIFY_SYSTEM, GENERIC_PURPOSE_SYSTEM
from app.generic_cascade.samples import build_classify_sample
from app.infrastructure.run_logs import RunLogs
from app.llm.client import LlmClient
from app.llm.settlement_normalize import normalize_settlement_purposes_with_llm
from app.parsing.input_parser import ParsedInput, parse_numbered_lines
from app.parsing.recovery_parser import recovery_operations_from_batch
from app.parsing.operation_filters import operation_is_usable


def parse_classify_payload(payload: dict[str, object] | None) -> ClassifyResult:
    if not payload:
        return ClassifyResult("unknown", "unknown", "", True, [])
    risks = payload.get("risks")
    risk_list = [str(item) for item in risks] if isinstance(risks, list) else []
    return ClassifyResult(
        layout_family=str(payload.get("layout_family") or "unknown"),
        amount_pattern=str(payload.get("amount_pattern") or "unknown"),
        operations_hint=str(payload.get("operations_hint") or ""),
        header_present=bool(payload.get("header_present", True)),
        risks=risk_list,
    )


def operations_system_with_hint(classify: ClassifyResult) -> str:
    from app.llm.prompts import OPERATIONS_SYSTEM

    hint = classify.operations_hint.strip()
    if not hint:
        return OPERATIONS_SYSTEM
    return (
        f"{OPERATIONS_SYSTEM}\n"
        f"Дополнительная подсказка по этой выписке (классификатор): {hint}\n"
        f"layout_family={classify.layout_family}, amount_pattern={classify.amount_pattern}\n"
    )


def extract_operations_batched(
    client: LlmClient,
    parsed: ParsedInput,
    classify: ClassifyResult,
    logs: RunLogs,
    max_concurrency: int,
) -> tuple[list[StatementOperation], int, int]:
    system_prompt = operations_system_with_hint(classify)
    operations: list[StatementOperation] = []
    recovered_batches = 0
    if not parsed.batches:
        return operations, 0, 0

    def process_batch(batch_index: int, batch_text: str) -> tuple[int, list[StatementOperation], bool]:
        payload = client.request_json(
            scope="cascade_operations",
            batch_index=batch_index,
            attempt_label=f"cascade_ops_{batch_index:04d}",
            system_prompt=system_prompt,
            user_text=batch_text,
        )
        if payload and isinstance(payload.get("operations"), list):
            items = payload.get("operations") or []
            parsed_ops = [
                normalize_operation(item)
                for item in items
                if isinstance(item, dict)
            ]
            parsed_ops = [op for op in parsed_ops if operation_is_usable(op)]
            if parsed_ops:
                return batch_index, parsed_ops, False
        recovered = recovery_operations_from_batch(batch_text, batch_index)
        logs.write_recovery(batch_index, len(recovered))
        return batch_index, recovered, True

    from concurrent.futures import ThreadPoolExecutor, as_completed

    workers = max(1, min(max_concurrency, len(parsed.batches)))
    results: dict[int, tuple[list[StatementOperation], bool]] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(process_batch, index + 1, batch_text)
            for index, batch_text in enumerate(parsed.batches)
        ]
        for future in as_completed(futures):
            batch_index, batch_ops, used_recovery = future.result()
            results[batch_index] = (batch_ops, used_recovery)

    for batch_index in sorted(results):
        batch_ops, used_recovery = results[batch_index]
        operations.extend(batch_ops)
        if used_recovery:
            recovered_batches += 1
    return operations, recovered_batches, len(parsed.batches)


def normalize_purposes_generic(
    client: LlmClient,
    operations: list[StatementOperation],
    logs: RunLogs,
    batch_size: int,
    max_concurrency: int,
) -> list[StatementOperation]:
    if not operations:
        return operations
    normalized, _ = normalize_settlement_purposes_with_llm(
        client,
        operations,
        logs,
        batch_size,
        max_concurrency,
        purpose_system=GENERIC_PURPOSE_SYSTEM,
    )
    return normalized


def run_generic_cascade(
    client: LlmClient,
    lines: list[str],
    logs: RunLogs,
    pipe_cfg: PipelineConfig,
    llm_max_concurrency: int,
    pdf_stem: str,
) -> CascadeResult:
    warnings: list[str] = []
    classify_payload = client.request_json(
        scope="cascade_classify",
        batch_index=0,
        attempt_label="cascade_classify_01",
        system_prompt=CLASSIFY_SYSTEM,
        user_text=build_classify_sample(lines),
    )
    classify = parse_classify_payload(classify_payload)
    logs.write_text("cascade_classify.json", json.dumps(classify_payload or {}, ensure_ascii=False, indent=2))

    parsed = parse_numbered_lines(lines, pipe_cfg.batch_size)
    header = StatementHeader()
    if classify.header_present and parsed.header_text.strip():
        header_payload = client.extract_header(parsed.header_text)
        if header_payload:
            header = normalize_header(header_payload)

    operations, recovered_batches, processed_batches = extract_operations_batched(
        client,
        parsed,
        classify,
        logs,
        llm_max_concurrency,
    )
    warnings.append(
        f"Cascade classify: {classify.layout_family}/{classify.amount_pattern}; "
        f"ops={len(operations)}; recovery_batches={recovered_batches}/{processed_batches}"
    )

    if pipe_cfg.settlement_llm_normalize and operations:
        operations = normalize_purposes_generic(
            client,
            operations,
            logs,
            pipe_cfg.settlement_llm_normalize_batch_size,
            llm_max_concurrency,
        )

    return CascadeResult(
        header=header,
        operations=operations,
        parse_strategy="generic_cascade",
        classify=classify,
        warnings=warnings,
        repair_rounds=0,
    )
