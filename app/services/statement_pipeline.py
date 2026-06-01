from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from app.core.config import OUTPUT_DIR, ensure_dirs, load_llm_config, load_pipeline_config, resolve_input_path
from app.export.data_normalizer import normalize_header, normalize_header_fields, normalize_operation
from app.export.excel_builder import build_statement_excel
from app.extraction.pdf_source import extract_pdf_lines
from app.formats.tbank_movement_ocr import (
    extract_tbank_header,
    group_tbank_operation_blocks,
    parse_tbank_operations_from_lines,
)
from app.formats.tbank_settlement_ocr import (
    extract_settlement_header,
    parse_settlement_operations_from_lines,
)
from app.infrastructure.run_logs import RunLogs
from app.infrastructure.service_contract import write_service_contract
from app.llm.client import LlmClient
from app.llm.settlement_normalize import normalize_settlement_purposes_with_llm
from app.llm.tbank_normalize import normalize_blocks_with_llm
from app.core.models import ParseRunResult, StatementHeader, StatementOperation
from app.parsing.input_parser import parse_numbered_lines
from app.parsing.recovery_parser import recovery_operations_from_batch
from app.generic_cascade.prompts import GENERIC_PURPOSE_SYSTEM
from app.generic_cascade.runner import run_generic_cascade
from app.llm.prompts import SETTLEMENT_PURPOSE_SYSTEM
from app.parsing.operation_filters import operation_is_usable
from app.parsing.router import ParseRoute, resolve_parse_route
from app.verification.post_run_verify import write_verification_report
from app.verification.repair_loop import run_verify_repair_loop


class StatementLlmPipeline:
    def __init__(self) -> None:
        ensure_dirs()
        self.llm_cfg = load_llm_config()
        self.pipe_cfg = load_pipeline_config()

    def parse_pdf(self, input_path: Path, output_path: Path | None = None) -> ParseRunResult:
        input_path = resolve_input_path(input_path)
        if not input_path.exists():
            raise FileNotFoundError(str(input_path))
        logs = RunLogs(run_name=f"run_{input_path.stem}")
        write_service_contract(logs)
        extraction = extract_pdf_lines(
            input_path,
            ocr_lang=self.pipe_cfg.ocr_lang,
            ocr_dpi=self.pipe_cfg.ocr_dpi,
        )
        logs.write_source("source_lines.txt", "\n".join(extraction.lines))
        meta_lines = [
            f"mode={extraction.mode}",
            f"pages={extraction.pages}",
            f"chars={extraction.char_count}",
            f"ocr_rotation_degrees={extraction.ocr_rotation_degrees}",
            f"ocr_layout={extraction.ocr_layout}",
            f"parse_mode={self.pipe_cfg.parse_mode}",
        ]
        if extraction.page_range is not None:
            meta_lines.extend(extraction.page_range.to_meta_lines())
        if extraction.skipped_pages:
            meta_lines.append(f"skipped_pages={','.join(str(p) for p in extraction.skipped_pages)}")
        logs.write_text("extraction_meta.txt", "\n".join(meta_lines) + "\n")

        parsed = parse_numbered_lines(extraction.lines, self.pipe_cfg.batch_size)
        logs.write_source("source_header.txt", parsed.header_text)
        logs.write_source("source_operations.txt", parsed.operations_text)

        client = LlmClient(self.llm_cfg, logs=logs)
        warnings: list[str] = []
        route = resolve_parse_route(extraction.lines, self.pipe_cfg.parse_mode)
        logs.write_text("parse_route.txt", f"{route.value}\n")

        parse_strategy = "llm_batches"
        recovered_batches = 0
        processed_batches = 0

        if route is ParseRoute.SETTLEMENT:
            parse_strategy, header, operations, recovered_batches, processed_batches = (
                self.parse_settlement(extraction.lines, client, logs, extraction.skipped_pages)
            )
            warnings.extend(self.settlement_warnings(recovered_batches, len(operations)))
        elif route is ParseRoute.MOVEMENT:
            parse_strategy, header, operations, recovered_batches, processed_batches = (
                self.parse_movement(extraction.lines, client, logs)
            )
            warnings.extend(self.movement_warnings(recovered_batches, processed_batches, operations))
        elif route is ParseRoute.CASCADE:
            cascade = run_generic_cascade(
                client,
                extraction.lines,
                logs,
                self.pipe_cfg,
                self.llm_cfg.max_concurrency,
                input_path.stem,
            )
            parse_strategy = cascade.parse_strategy
            header = cascade.header
            operations = cascade.operations
            warnings.extend(cascade.warnings)
            if extraction.mode == "ocr":
                warnings.append("Cascade + OCR: проверьте verify report.")
        else:
            if self.pipe_cfg.parse_mode == "structured_only":
                warnings.append(
                    "structured_only: плагин не найден, fallback на generic cascade."
                )
            header = self.extract_header(client, parsed.header_text)
            operations, recovered_batches, processed_batches = self.extract_all_operations(
                client, parsed.batches, logs, header
            )
            if extraction.mode == "ocr":
                warnings.append("Использован OCR; проверьте суммы и ИНН вручную.")
            if recovered_batches:
                warnings.append(
                    f"Recovery: {recovered_batches} из {processed_batches} батчей."
                )

        logs.write_text("parse_strategy.txt", parse_strategy + "\n")

        repair_rounds = 0
        if self.pipe_cfg.verify_repair and self.pipe_cfg.cascade_max_repair_rounds > 0:
            purpose_system: str | None = None
            if self.pipe_cfg.settlement_llm_normalize:
                if parse_strategy.startswith("generic_cascade"):
                    purpose_system = GENERIC_PURPOSE_SYSTEM
                elif parse_strategy.startswith("tbank_settlement"):
                    purpose_system = SETTLEMENT_PURPOSE_SYSTEM

            normalize_fn = None
            if purpose_system:

                def normalize_fn(ops: list[StatementOperation]) -> list[StatementOperation]:
                    normalized, _ = normalize_settlement_purposes_with_llm(
                        client,
                        ops,
                        logs,
                        self.pipe_cfg.settlement_llm_normalize_batch_size,
                        self.llm_cfg.max_concurrency,
                        purpose_system=purpose_system,
                    )
                    return normalized

            operations, repair_rounds, verification, repair_warnings = run_verify_repair_loop(
                client,
                extraction.lines,
                operations,
                header,
                parse_strategy,
                input_path.stem,
                self.pipe_cfg.cascade_max_repair_rounds,
                logs,
                normalize_after_repair=normalize_fn,
            )
            warnings.extend(repair_warnings)
        else:
            from app.verification.post_run_verify import run_post_verification

            verification = run_post_verification(
                extraction.lines,
                parse_strategy,
                operations,
                header,
                input_path.stem,
            )

        if output_path is None:
            output_path = OUTPUT_DIR / f"{input_path.stem}-llm-output.xlsx"
        build_statement_excel(output_path, header, operations)

        write_verification_report(logs.path, verification)
        if verification.status == "FAIL":
            warnings.append(f"Верификация: FAIL — {', '.join(verification.issues[:5])}")
        elif verification.status == "WARN":
            warnings.append(f"Верификация: WARN — {', '.join(verification.issues[:5])}")
        else:
            warnings.append("Верификация: PASS")

        return ParseRunResult(
            input_path=str(input_path),
            output_path=str(output_path),
            logs_dir=logs.path,
            total_operations=len(operations),
            recovered_batches=recovered_batches if parse_strategy == "llm_batches" else 0,
            processed_batches=processed_batches if parse_strategy == "llm_batches" else 0,
            extraction_mode=extraction.mode,
            parse_strategy=parse_strategy,
            header=header,
            warnings=warnings,
            verification_status=verification.status,
            verification_issues=verification.issues,
        )

    def parse_settlement(
        self,
        lines: list[str],
        client: LlmClient,
        logs: RunLogs,
        skipped_pages: list[int],
    ) -> tuple[str, StatementHeader, list[StatementOperation], int, int]:
        parse_strategy = "tbank_settlement_ocr"
        header = extract_settlement_header(lines)
        operations = parse_settlement_operations_from_lines(lines)
        recovered_batches = 0
        processed_batches = 0
        if self.pipe_cfg.settlement_llm_normalize and operations:
            parse_strategy = "tbank_settlement_ocr+llm_purpose"
            operations, recovered_batches = normalize_settlement_purposes_with_llm(
                client,
                operations,
                logs,
                self.pipe_cfg.settlement_llm_normalize_batch_size,
                self.llm_cfg.max_concurrency,
            )
            processed_batches = (
                len(operations) + self.pipe_cfg.settlement_llm_normalize_batch_size - 1
            ) // self.pipe_cfg.settlement_llm_normalize_batch_size
        parsed = parse_numbered_lines(lines, self.pipe_cfg.batch_size)
        if header_needs_llm(header):
            header = merge_header(header, self.extract_header(client, parsed.header_text))
        return parse_strategy, header, operations, recovered_batches, processed_batches

    def parse_movement(
        self,
        lines: list[str],
        client: LlmClient,
        logs: RunLogs,
    ) -> tuple[str, StatementHeader, list[StatementOperation], int, int]:
        header = extract_tbank_header(lines)
        blocks = group_tbank_operation_blocks(lines)
        logs.write_text("tbank_blocks_count.txt", f"{len(blocks)}\n")
        if self.pipe_cfg.tbank_llm_normalize:
            parse_strategy = "tbank_movement_ocr+llm_normalize"
            operations, recovered_batches = normalize_blocks_with_llm(
                client,
                blocks,
                logs,
                self.pipe_cfg.tbank_llm_normalize_batch_size,
                self.llm_cfg.max_concurrency,
            )
            processed_batches = (
                (len(blocks) + self.pipe_cfg.tbank_llm_normalize_batch_size - 1)
                // self.pipe_cfg.tbank_llm_normalize_batch_size
            )
        else:
            parse_strategy = "tbank_movement_ocr"
            operations = parse_tbank_operations_from_lines(lines)
            recovered_batches = 0
            processed_batches = 0
        parsed = parse_numbered_lines(lines, self.pipe_cfg.batch_size)
        if header_needs_llm(header):
            header = merge_header(header, self.extract_header(client, parsed.header_text))
        return parse_strategy, header, operations, recovered_batches, processed_batches

    def settlement_warnings(self, purpose_fallback: int, operation_count: int) -> list[str]:
        if purpose_fallback:
            return [
                f"Т-Банк выписка: {operation_count} операций, LLM-назначения "
                f"(fallback-батчей: {purpose_fallback})."
            ]
        return [f"Т-Банк выписка по счёту: {operation_count} операций (structure + optional LLM purpose)."]

    def movement_warnings(
        self,
        fallback_batches: int,
        block_batches: int,
        operations: list[StatementOperation],
    ) -> list[str]:
        return [
            f"Т-Банк ДДС: {len(operations)} операций, LLM-нормализация "
            f"(fallback-батчей: {fallback_batches}, батчей: {block_batches})."
        ]

    def extract_header(self, client: LlmClient, header_text: str) -> StatementHeader:
        if not header_text.strip():
            return StatementHeader()
        payload = client.extract_header(header_text)
        if not payload:
            return StatementHeader()
        return normalize_header(payload)

    def extract_all_operations(
        self,
        client: LlmClient,
        batches: list[str],
        logs: RunLogs,
        header: StatementHeader,
    ) -> tuple[list[StatementOperation], int, int]:
        if not batches:
            return [], 0, 0
        operations: list[StatementOperation] = []
        recovered_batches = 0
        workers = max(1, min(self.llm_cfg.max_concurrency, len(batches)))

        def process_batch(batch_index: int, batch_text: str) -> tuple[int, list[StatementOperation], bool]:
            from app.formats.tbank_movement_ocr import detect_tbank_movement_reference

            batch_lines = batch_text.splitlines()
            if detect_tbank_movement_reference(batch_lines):
                parsed_ops = parse_tbank_operations_from_lines(batch_lines)
                if parsed_ops:
                    return batch_index, parsed_ops, False
            payload = client.extract_operations(batch_text, batch_index)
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

        results: dict[int, tuple[list[StatementOperation], bool]] = {}
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(process_batch, index + 1, batch_text)
                for index, batch_text in enumerate(batches)
            ]
            for future in as_completed(futures):
                batch_index, batch_ops, used_recovery = future.result()
                results[batch_index] = (batch_ops, used_recovery)

        for batch_index in sorted(results):
            batch_ops, used_recovery = results[batch_index]
            operations.extend(batch_ops)
            if used_recovery:
                recovered_batches += 1
            if batch_index % self.pipe_cfg.checkpoint_interval == 0:
                checkpoint_path = OUTPUT_DIR / f"checkpoint_{batch_index:04d}.xlsx"
                build_statement_excel(checkpoint_path, header, operations)

        return operations, recovered_batches, len(batches)


def header_needs_llm(header: StatementHeader) -> bool:
    if not header.debtor_account_number:
        return True
    name = header.debtor_name.strip()
    if not name or len(name) < 6:
        return True
    if re.search(r"(?i)rub|rur|₽", name):
        return True
    if re.search(r"\d{2}\.\d{2}\.\d{4}", name):
        return True
    return False


def merge_header(primary: StatementHeader, fallback: StatementHeader) -> StatementHeader:
    merged = StatementHeader(
        debtor_bank_name=primary.debtor_bank_name or fallback.debtor_bank_name,
        debtor_account_number=primary.debtor_account_number or fallback.debtor_account_number,
        currency_code=primary.currency_code or fallback.currency_code,
        debtor_name=primary.debtor_name or fallback.debtor_name,
        debtor_inn=primary.debtor_inn or fallback.debtor_inn,
    )
    return normalize_header_fields(merged)
