from __future__ import annotations

from collections.abc import Callable

from app.core.models import StatementHeader, StatementOperation
from app.generic_cascade.critic import critic_repair
from app.infrastructure.run_logs import RunLogs
from app.llm.client import LlmClient
from app.verification.post_run_verify import VerificationReport, run_post_verification

REPAIR_ISSUE_PREFIXES = (
    "low_ocr_coverage",
    "warn_ocr_coverage",
    "both_sides_positive",
    "empty_purpose",
    "pipeline_reparse_mismatch",
    "etalon_failed",
)


def issues_need_repair(issues: list[str]) -> bool:
    for issue in issues:
        if issue.startswith(REPAIR_ISSUE_PREFIXES):
            return True
    return False


def run_verify_repair_loop(
    client: LlmClient,
    source_lines: list[str],
    operations: list[StatementOperation],
    header: StatementHeader,
    parse_strategy: str,
    pdf_stem: str,
    max_repair_rounds: int,
    logs: RunLogs | None,
    normalize_after_repair: Callable[[list[StatementOperation]], list[StatementOperation]] | None = None,
) -> tuple[list[StatementOperation], int, VerificationReport, list[str]]:
    warnings: list[str] = []
    repair_rounds = 0
    report = run_post_verification(source_lines, parse_strategy, operations, header, pdf_stem)

    while repair_rounds < max_repair_rounds:
        if report.status == "PASS":
            break
        if not issues_need_repair(report.issues):
            break
        repair_rounds += 1
        operations = critic_repair(client, operations, report.issues, source_lines, logs)
        if normalize_after_repair:
            operations = normalize_after_repair(operations)
        report = run_post_verification(source_lines, parse_strategy, operations, header, pdf_stem)

    if repair_rounds and report.status != "PASS":
        warnings.append(f"Verify repair: {report.status} после {repair_rounds} раунд(ов)")
    elif repair_rounds:
        warnings.append(f"Verify repair: PASS после {repair_rounds} раунд(ов)")

    return operations, repair_rounds, report, warnings
