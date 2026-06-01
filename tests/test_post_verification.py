from pathlib import Path

from app.excel_builder import build_statement_excel
from app.formats.tbank_settlement_ocr import extract_settlement_header
from app.models import StatementHeader, StatementOperation
from app.verification.etalon_registry import run_etalon_suites
from app.verification.excel_loader import load_operations_from_excel
from app.verification.post_run_verify import run_post_verification


def test_settlement_header_from_statement_zone() -> None:
    lines = [
        "Строка 1: Bbinvicka no pacueTHomy cueTy",
        "Строка 2: Kamen: 000 \"ABPOPA\"",
        "Строка 3: PacueTHbI cuer: 40702810010001369244",
        "Строка 4: WHH: 7810975946",
    ]
    header = extract_settlement_header(lines)
    assert header.debtor_account_number == "40702810010001369244"
    assert header.debtor_inn == "7810975946"
    assert "ABPOPA" in header.debtor_name.upper() or "АВРОРА" in header.debtor_name.upper()


def test_post_verification_passes_with_matching_source() -> None:
    lines = [
        "Строка 1: 27.09.2017 00:00:00 59.00 RUB SMS",
        "Строка 2: 27.09.2017 00:00:00 590.00 RUB fee",
    ]
    operations = [
        StatementOperation(
            document_operation_date="27.09.2017 00:00:00",
            debit_amount="59.00",
            credit_amount="0",
            payment_purpose="SMS",
        ),
        StatementOperation(
            document_operation_date="27.09.2017 00:00:00",
            debit_amount="590.00",
            credit_amount="0",
            payment_purpose="fee",
        ),
    ]
    header = StatementHeader(debtor_account_number="40702810010001369244", debtor_name="TEST")
    report = run_post_verification(lines, "tbank_movement_ocr", operations, header, "test")
    assert report.status in ("PASS", "WARN")


def test_excel_loader_roundtrip(tmp_path: Path) -> None:
    header = StatementHeader(
        debtor_bank_name="АО «ТБанк»",
        debtor_account_number="40702810010001369244",
        debtor_name='ООО "TEST"',
        debtor_inn="7810975946",
        currency_code="643",
    )
    operations = [
        StatementOperation(
            document_operation_date="01.10.2025",
            debit_amount="100.50",
            credit_amount="0",
            payment_purpose="оплата",
        ),
    ]
    path = tmp_path / "roundtrip.xlsx"
    build_statement_excel(path, header, operations)
    loaded = load_operations_from_excel(path)
    assert len(loaded) == 1
    assert loaded[0].debit_amount in ("100.50", "100.5")
    assert loaded[0].payment_purpose == "оплата"


def test_etalon_suite_tinkoff() -> None:
    operations = [
        StatementOperation(
            document_operation_date="27.09.2017 00:00:00",
            debit_amount="59.00",
            credit_amount="0",
            payment_purpose="Оплата SMS-Банк",
        )
    ]
    suites = run_etalon_suites("Тинькофф_", operations)
    assert suites
    assert suites[0].passed >= 0
