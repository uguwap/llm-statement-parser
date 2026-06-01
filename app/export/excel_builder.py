from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook

from app.models import StatementHeader, StatementOperation

HEADER_LABELS = (
    "наименование банка кредитных организаций",
    "выписка по счету",
    "код валюты",
    "клиент:",
    "инн",
)

GROUP_HEADERS = (
    ("", 4),
    ("Реквизиты документа, на основании которого была совершенна операция по счету", 3),
    ("Реквизиты плательщика/получателя денежных средств", 4),
    ("Сумма операции по счету", 2),
    ("", 1),
    ("Реквизиты банка плательщика/получателя денежных средств", 3),
)

SUB_HEADERS = (
    "вид (шифр) или ВО",
    "номер или номер документа",
    "Дата совершения операции (dd.mm.yyyy) или дата проводки",
    "наименование/ФИО",
    "ИНН/КИО",
    "КПП",
    "номер счета",
    "По дебету",
    "По кредиту",
    "Назначение платежа",
    "номер корреспондентского счета",
    "наименование",
    "БИК",
)

ROW_KEYS = (
    "document_type_code",
    "document_number",
    "document_operation_date",
    "payer_or_recipient_name",
    "payer_or_recipient_inn",
    "payer_or_recipient_kpp",
    "account_number",
    "debit_amount",
    "credit_amount",
    "payment_purpose",
    "correspondent_account_number",
    "payer_or_recipient_bank",
    "bank_bik",
)


def build_statement_excel(
    path: Path,
    header: StatementHeader,
    operations: list[StatementOperation],
) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Выписка"

    header_values = (
        header.debtor_bank_name,
        header.debtor_account_number,
        header.currency_code,
        header.debtor_name,
        header.debtor_inn,
    )
    for row_idx, (label, value) in enumerate(zip(HEADER_LABELS, header_values), start=1):
        ws.cell(row=row_idx, column=1, value=label)
        ws.cell(row=row_idx, column=2, value=value)

    table_start = len(HEADER_LABELS) + 2
    col = 1
    for title, span in GROUP_HEADERS:
        if title:
            ws.cell(row=table_start, column=col, value=title)
        col += span

    for offset, title in enumerate(SUB_HEADERS):
        ws.cell(row=table_start + 1, column=offset + 1, value=title)

    data_start = table_start + 2
    for row_offset, operation in enumerate(operations):
        row_dict = operation.to_row_dict(header)
        for col_offset, key in enumerate(ROW_KEYS, start=1):
            ws.cell(row=data_start + row_offset, column=col_offset, value=row_dict.get(key, ""))

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
