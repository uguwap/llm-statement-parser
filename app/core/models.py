from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class StatementHeader:
    debtor_bank_name: str = ""
    debtor_account_number: str = ""
    currency_code: str = ""
    debtor_name: str = ""
    debtor_inn: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "debtor_bank_name": self.debtor_bank_name,
            "debtor_account_number": self.debtor_account_number,
            "currency_code": self.currency_code,
            "debtor_name": self.debtor_name,
            "debtor_inn": self.debtor_inn,
        }


@dataclass
class StatementOperation:
    source_lines: str = ""
    document_operation_date: str = ""
    document_number: str = ""
    document_type_code: str = ""
    document_date: str = ""
    debit_amount: str = "0"
    credit_amount: str = "0"
    payer_or_recipient_name: str = ""
    payer_or_recipient_inn: str = ""
    payer_or_recipient_kpp: str = ""
    account_number: str = ""
    bank_bik: str = ""
    payer_or_recipient_bank: str = ""
    correspondent_account_number: str = ""
    payment_purpose: str = ""
    recovery: bool = False

    def to_row_dict(self, header: StatementHeader) -> dict[str, str]:
        return {
            "debtor_account_number": header.debtor_account_number,
            "currency_code": header.currency_code,
            "debtor_name": header.debtor_name,
            "debtor_bank_name": header.debtor_bank_name,
            "debtor_inn": header.debtor_inn,
            "document_type_code": self.document_type_code,
            "document_number": self.document_number,
            "document_operation_date": self.document_operation_date,
            "document_date": self.document_date or self.document_operation_date,
            "payer_or_recipient_name": self.payer_or_recipient_name,
            "payer_or_recipient_inn": self.payer_or_recipient_inn,
            "payer_or_recipient_kpp": self.payer_or_recipient_kpp,
            "account_number": self.account_number,
            "debit_amount": self.debit_amount,
            "credit_amount": self.credit_amount,
            "payment_purpose": self.payment_purpose,
            "correspondent_account_number": self.correspondent_account_number,
            "payer_or_recipient_bank": self.payer_or_recipient_bank,
            "bank_bik": self.bank_bik,
        }


@dataclass
class ParseRunResult:
    input_path: str
    output_path: str
    logs_dir: str
    total_operations: int
    recovered_batches: int
    processed_batches: int
    extraction_mode: str
    parse_strategy: str = ""
    header: StatementHeader = field(default_factory=StatementHeader)
    warnings: list[str] = field(default_factory=list)
    verification_status: str = ""
    verification_issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_path": self.input_path,
            "output_path": self.output_path,
            "logs_dir": self.logs_dir,
            "total_operations": self.total_operations,
            "recovered_batches": self.recovered_batches,
            "processed_batches": self.processed_batches,
            "recovery_rate": (
                self.recovered_batches / self.processed_batches
                if self.processed_batches
                else 0.0
            ),
            "extraction_mode": self.extraction_mode,
            "parse_strategy": self.parse_strategy,
            "header": self.header.to_dict(),
            "warnings": self.warnings,
            "verification_status": self.verification_status,
            "verification_issues": self.verification_issues,
        }
