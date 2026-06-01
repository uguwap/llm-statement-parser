from __future__ import annotations

import re

from app.formats.tbank_movement_ocr import parse_tbank_operations_from_lines
from app.models import StatementOperation


def recovery_operations_from_batch(batch_text: str, batch_index: int) -> list[StatementOperation]:
    structured = parse_tbank_operations_from_lines(batch_text.splitlines())
    if structured:
        return structured
    blocks = split_operation_blocks(batch_text)
    if not blocks:
        return [
            StatementOperation(
                source_lines=f"batch-{batch_index}",
                payment_purpose=batch_text.strip(),
                debit_amount="0",
                credit_amount="0",
                recovery=True,
            )
        ]
    operations: list[StatementOperation] = []
    for block in blocks:
        operations.append(parse_block_to_operation(block))
    return operations


def split_operation_blocks(batch_text: str) -> list[str]:
    lines = [line.strip() for line in batch_text.splitlines() if line.strip()]
    if not lines:
        return []
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if looks_like_new_operation(line) and current:
            blocks.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        blocks.append(current)
    return ["\n".join(block) for block in blocks if block]


def looks_like_new_operation(line: str) -> bool:
    body = re.sub(r"^Строка\s+\d+:\s*", "", line)
    body = re.sub(r"^\[стр\.\d+\]\s*", "", body)
    has_date = bool(re.search(r"\b\d{2}[./]\d{2}[./]\d{2,4}\b", body))
    has_amount = bool(re.search(r"\b\d{1,3}(?:[ \u00a0]\d{3})*[.,]\d{2}\b", body))
    return has_date and has_amount


def parse_block_to_operation(block: str) -> StatementOperation:
    flat = re.sub(r"^Строка\s+\d+:\s*", "", block, flags=re.MULTILINE)
    flat = re.sub(r"^\[стр\.\d+\]\s*", "", flat, flags=re.MULTILINE)
    date_match = re.search(r"\b(\d{2}[./]\d{2}[./]\d{2,4})\b", flat)
    amounts = re.findall(r"\b(\d{1,3}(?:[ \u00a0]\d{3})*[.,]\d{2})\b", flat)
    inns = re.findall(r"\b(\d{10}|\d{12})\b", flat)
    accounts = re.findall(r"\b([245]\d{19})\b", re.sub(r"\D", " ", flat))
    bik = re.findall(r"\b(\d{9})\b", flat)
    debit = "0"
    credit = "0"
    signed = re.search(
        r"(?P<sign>[+-])\s*(?P<amount>(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)[.,]\d{2})",
        flat,
    )
    if signed:
        from app.data_normalizer import normalize_amount

        amount = normalize_amount(signed.group("amount"))
        if signed.group("sign") == "-":
            debit = amount
        else:
            credit = amount
    elif amounts:
        normalized = amounts[0].replace(" ", "").replace("\u00a0", "").replace(",", ".")
        if "дебет" in flat.lower():
            debit = normalized
        elif "кредит" in flat.lower():
            credit = normalized
        else:
            credit = normalized
    return StatementOperation(
        source_lines=block[:120],
        document_operation_date=date_match.group(1) if date_match else "",
        debit_amount=debit,
        credit_amount=credit,
        payer_or_recipient_inn=inns[0] if inns else "",
        account_number=accounts[0] if accounts else "",
        bank_bik=bik[0] if bik else "",
        payment_purpose=flat.strip(),
        recovery=True,
    )
