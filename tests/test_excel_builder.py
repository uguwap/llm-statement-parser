from pathlib import Path

from openpyxl import load_workbook

from app.excel_builder import build_statement_excel
from app.models import StatementHeader, StatementOperation


def test_build_statement_excel_writes_legacy_header(tmp_path: Path) -> None:
    header = StatementHeader(
        debtor_bank_name="АО ТБанк",
        debtor_account_number="40702810100000000001",
        currency_code="643",
        debtor_name='ООО "Тест"',
        debtor_inn="7701234567",
    )
    operations = [
        StatementOperation(
            document_operation_date="01.02.2024",
            debit_amount="0",
            credit_amount="1500.00",
            payment_purpose="Оплата по счёту",
            payer_or_recipient_name="ООО Контрагент",
            payer_or_recipient_inn="5029123456",
        )
    ]
    target = tmp_path / "out.xlsx"
    build_statement_excel(target, header, operations)
    wb = load_workbook(target)
    ws = wb.active
    assert ws["A1"].value == "наименование банка кредитных организаций"
    assert ws["B2"].value == "40702810100000000001"
    assert ws.max_row >= 9
