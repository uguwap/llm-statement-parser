from __future__ import annotations

from dataclasses import dataclass

from app.models import StatementHeader, StatementOperation


@dataclass(frozen=True)
class OperationQuality:
    both_sides_positive: int
    empty_purpose: int
    duplicate_keys: int
    debit_total: float
    credit_total: float


def amount_value(raw: str) -> float:
    try:
        return float(raw.replace(" ", ""))
    except ValueError:
        return 0.0


def operation_key(operation: StatementOperation) -> tuple[str, str, str, str]:
    return (
        operation.document_operation_date[:10],
        operation.debit_amount,
        operation.credit_amount,
        operation.payment_purpose[:40],
    )


def assess_operation_quality(operations: list[StatementOperation]) -> OperationQuality:
    both_sides = 0
    empty_purpose = 0
    seen: dict[tuple[str, str, str, str], int] = {}
    debit_total = 0.0
    credit_total = 0.0
    for operation in operations:
        debit = amount_value(operation.debit_amount)
        credit = amount_value(operation.credit_amount)
        debit_total += debit
        credit_total += credit
        if debit > 0 and credit > 0:
            both_sides += 1
        if len(operation.payment_purpose.strip()) < 3:
            empty_purpose += 1
        key = operation_key(operation)
        seen[key] = seen.get(key, 0) + 1
    duplicates = sum(count - 1 for count in seen.values() if count > 1)
    return OperationQuality(
        both_sides_positive=both_sides,
        empty_purpose=empty_purpose,
        duplicate_keys=duplicates,
        debit_total=debit_total,
        credit_total=credit_total,
    )


def assess_header_quality(header: StatementHeader) -> list[str]:
    issues: list[str] = []
    if not header.debtor_account_number:
        issues.append("header_missing_account")
    if not header.debtor_name or len(header.debtor_name.strip()) < 4:
        issues.append("header_missing_name")
    if header.debtor_inn and len(header.debtor_inn) not in (10, 12):
        issues.append("header_inn_length")
    if header.debtor_inn and not header.debtor_inn.isdigit():
        issues.append("header_inn_format")
    return issues
