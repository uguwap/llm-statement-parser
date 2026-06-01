from __future__ import annotations

from app.core.models import StatementOperation


def operation_is_usable(operation: StatementOperation) -> bool:
    has_amount = operation.debit_amount not in ("0", "0.00") or operation.credit_amount not in (
        "0",
        "0.00",
    )
    return has_amount and len(operation.payment_purpose.strip()) >= 3
