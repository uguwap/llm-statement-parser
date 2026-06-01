from __future__ import annotations

import re

from app.models import StatementHeader, StatementOperation


def normalize_amount(value: object) -> str:
    if value is None:
        return "0"
    raw = str(value).strip()
    if not raw or raw.lower() in ("null", "none"):
        return "0"
    signed = False
    if raw.startswith("-") or raw.startswith("+"):
        signed = raw[0] == "-"
        raw = raw[1:].strip()
    cleaned = raw.replace("\u00a0", " ").replace(" ", "")
    cleaned = cleaned.replace(",", ".")
    cleaned = re.sub(r"(?i)rub|rur|₽", "", cleaned)
    cleaned = re.sub(r"[^0-9.\-]", "", cleaned)
    if re.fullmatch(r"\d+-\d{2}", cleaned):
        cleaned = cleaned.replace("-", ".", 1)
    if not cleaned or cleaned in (".", "-"):
        return "0"
    try:
        number = float(cleaned)
    except ValueError:
        return raw
    if signed:
        number = abs(number)
    return f"{number:.2f}"


def normalize_digits(value: object, length: int | None = None) -> str:
    if value is None:
        return ""
    digits = re.sub(r"\D+", "", str(value))
    if not digits:
        return str(value).strip()
    if length and len(digits) != length:
        return digits
    return digits


def normalize_inn(value: object) -> str:
    digits = normalize_digits(value)
    if re.fullmatch(r"\d{10}|\d{12}", digits):
        return digits
    return str(value).strip() if value is not None else ""


def normalize_header(payload: dict[str, object]) -> StatementHeader:
    return StatementHeader(
        debtor_bank_name=str_or_empty(payload.get("debtor_bank_name")),
        debtor_account_number=normalize_digits(payload.get("debtor_account_number"), 20),
        currency_code=normalize_currency(payload.get("currency_code")),
        debtor_name=str_or_empty(payload.get("debtor_name")),
        debtor_inn=normalize_inn(payload.get("debtor_inn")),
    )


def normalize_operation(item: dict[str, object]) -> StatementOperation:
    debit = normalize_amount(item.get("debit_amount"))
    credit = normalize_amount(item.get("credit_amount"))
    purpose = str_or_empty(item.get("payment_purpose"))
    if debit in ("0", "0.00") and credit in ("0", "0.00"):
        debit, credit = amounts_from_signed_purpose(purpose)
    if debit not in ("0", "0.00") and credit not in ("0", "0.00"):
        try:
            if float(debit) >= float(credit):
                credit = "0"
            else:
                debit = "0"
        except ValueError:
            credit = "0"
    return StatementOperation(
        source_lines=str_or_empty(item.get("source_lines")),
        document_operation_date=str_or_empty(item.get("document_operation_date")),
        document_number=str_or_empty(item.get("document_number")),
        document_type_code=str_or_empty(item.get("document_type_code")),
        document_date=str_or_empty(item.get("document_date")),
        debit_amount=debit,
        credit_amount=credit,
        payer_or_recipient_name=str_or_empty(item.get("payer_or_recipient_name")),
        payer_or_recipient_inn=normalize_inn(item.get("payer_or_recipient_inn")),
        payer_or_recipient_kpp=normalize_digits(item.get("payer_or_recipient_kpp")),
        account_number=normalize_digits(item.get("account_number"), 20),
        bank_bik=normalize_digits(item.get("bank_bik"), 9),
        payer_or_recipient_bank=str_or_empty(item.get("payer_or_recipient_bank")),
        correspondent_account_number=normalize_digits(item.get("correspondent_account_number"), 20),
        payment_purpose=purpose,
    )


def amounts_from_signed_purpose(purpose: str) -> tuple[str, str]:
    match = re.search(
        r"(?P<sign>[+-])\s*(?P<amount>(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)[.,]\d{2})\s*(?:RUB|RUR|₽)?",
        purpose,
        re.IGNORECASE,
    )
    if not match:
        return "0", "0"
    amount = normalize_amount(match.group("amount"))
    if match.group("sign") == "-":
        return amount, "0"
    return "0", amount


def normalize_header_fields(header: StatementHeader) -> StatementHeader:
    header.debtor_bank_name = header.debtor_bank_name or ""
    header.debtor_account_number = normalize_digits(header.debtor_account_number, 20)
    header.currency_code = normalize_currency(header.currency_code) or "643"
    header.debtor_name = str_or_empty(header.debtor_name)
    header.debtor_inn = normalize_inn(header.debtor_inn)
    return header


def normalize_currency(value: object) -> str:
    raw = str_or_empty(value)
    if not raw:
        return ""
    upper = raw.upper()
    if upper in ("RUB", "RUR"):
        return "643"
    digits = re.sub(r"\D+", "", raw)
    if digits == "810":
        return "643"
    if re.fullmatch(r"\d{3}", digits):
        return digits
    return raw


def str_or_empty(value: object) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() in ("null", "none"):
        return ""
    return text
