from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from app.models import StatementOperation

DATE_COL_HINT = re.compile(r"дата\s+соверш", re.IGNORECASE)
DEBIT_COL_HINT = re.compile(r"по\s+дебет", re.IGNORECASE)
CREDIT_COL_HINT = re.compile(r"по\s+кредит", re.IGNORECASE)
PURPOSE_COL_HINT = re.compile(r"назначен", re.IGNORECASE)


def find_statement_table_bounds(raw: pd.DataFrame) -> tuple[int, dict[str, int]]:
    scan_rows = min(35, len(raw))
    scan_cols = min(20, raw.shape[1])
    for row_idx in range(scan_rows):
        col_map: dict[str, int] = {}
        for col_idx in range(scan_cols):
            cell = raw.iat[row_idx, col_idx]
            if pd.isna(cell):
                continue
            text = str(cell).strip()
            if not text:
                continue
            if DATE_COL_HINT.search(text):
                col_map["date"] = col_idx
            elif DEBIT_COL_HINT.search(text):
                col_map["debit"] = col_idx
            elif CREDIT_COL_HINT.search(text):
                col_map["credit"] = col_idx
            elif PURPOSE_COL_HINT.search(text):
                col_map["purpose"] = col_idx
        if {"date", "debit", "credit", "purpose"}.issubset(col_map):
            return row_idx + 1, col_map
    return 8, {"date": 2, "debit": 7, "credit": 8, "purpose": 9}


def load_operations_from_excel(path: Path) -> list[StatementOperation]:
    raw = pd.read_excel(path, sheet_name=0, header=None)
    data_start, columns = find_statement_table_bounds(raw)
    data = raw.iloc[data_start:].copy()
    operations: list[StatementOperation] = []
    for _, record in data.iterrows():
        date_cell = record.iloc[columns["date"]]
        if pd.isna(date_cell):
            continue
        date_text = str(date_cell).strip()
        if not date_text or date_text.lower() in ("nan", "none"):
            continue
        debit = record.iloc[columns["debit"]]
        credit = record.iloc[columns["credit"]]
        purpose_cell = record.iloc[columns["purpose"]]
        debit_text = "0" if pd.isna(debit) else str(debit).strip()
        credit_text = "0" if pd.isna(credit) else str(credit).strip()
        purpose = "" if pd.isna(purpose_cell) else str(purpose_cell).strip()
        if debit_text in ("0", "0.0", "0.00") and credit_text in ("0", "0.0", "0.00"):
            continue
        operations.append(
            StatementOperation(
                document_operation_date=date_text,
                document_date=date_text[:10],
                debit_amount=debit_text,
                credit_amount=credit_text,
                payment_purpose=purpose,
            )
        )
    return operations
