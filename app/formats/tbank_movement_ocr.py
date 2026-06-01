from __future__ import annotations

import re

from app.data_normalizer import normalize_amount, normalize_header_fields
from app.models import StatementHeader, StatementOperation

LINE_PREFIX_RE = re.compile(
    r"^Строка\s+\d+:\s*(?:\[стр\.\d+\]\s*)?",
    re.IGNORECASE,
)

MARKER_RE = re.compile(
    r"движени[ея]\s+денежн|движени[ея]\s+.*cpeact|tbank|tinkoff|ту?нь?ко?ф",
    re.IGNORECASE,
)

ACCOUNT_RE = re.compile(r"\b(\d{20})\b")
OPERATION_START_RE = re.compile(
    r"(?P<date>\d{2}\.\d{2}\.\d{4})\s+"
    r"(?P<time>\d{1,2}:\d{2}(?::\d{2})?)",
)
DATE_TIME_AMOUNT_RE = re.compile(
    r"(?P<date>\d{2}\.\d{2}\.\d{4})\s+"
    r"(?P<time>\d{1,2}:\d{2}(?::\d{2})?)\s*"
    r"(?P<sign>[+-])?\s*"
    r"(?P<amount>(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)[.,]\d{2})\s*"
    r"(?:RUB|RUR|₽)?\s*"
    r"(?P<purpose>.*)$",
    re.IGNORECASE,
)
DATE_TIME_RUB_WITHOUT_AMOUNT_RE = re.compile(
    r"(?P<date>\d{2}\.\d{2}\.\d{4})\s+"
    r"(?P<time>\d{1,2}:\d{2}(?::\d{2})?)\s*"
    r"(?P<sign>[+-])?\s*"
    r"(?:RUB|RUR|₽)\s*"
    r"(?P<purpose>.*)$",
    re.IGNORECASE,
)
LOOSE_AMOUNT_IN_TEXT_RE = re.compile(
    r"(?P<sign>[+-])?\s*"
    r"(?P<amount>(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)[.,]\d{2})"
    r"(?:\s*(?:RUB|RUR|₽))?",
    re.IGNORECASE,
)
ORPHAN_AMOUNT_RE = re.compile(
    r"^(?:(?P<sign>[+-])\s*)?"
    r"(?P<amount>(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)[.,]\d{2})\s*"
    r"(?:RUB|RUR|₽)?\s*"
    r"(?P<purpose>.*)$",
    re.IGNORECASE,
)
SKIP_LINE_RE = re.compile(
    r"^(?:cnpaska|cnpaBka|cnpaB|nata\s+v\s+bpema|npenocta|ana\s+nony|"
    r"abukehme|движен|справка|дата\s+и\s+время|предостав|a\\by>kehnme)",
    re.IGNORECASE,
)
PAGE_NOISE_RE = re.compile(r"^--\s*\d+\s+of\s+\d+\s*--$", re.IGNORECASE)
DATE_HEAD_WITHOUT_AMOUNT_RE = re.compile(
    r"^(?P<date>\d{2}\.\d{2}\.\d{4})(?:\s+(?P<tail>.*))?$"
)
TIME_AMOUNT_HEAD_RE = re.compile(
    r"^(?P<time>\d{1,2}:\d{2}(?::\d{2})?)\s*"
    r"(?P<sign>[+-])?\s*"
    r"(?P<amount>(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)[.,]\d{2})\s*"
    r"(?:RUB|RUR|₽)?\s*"
    r"(?P<purpose>.*)$",
    re.IGNORECASE,
)


def strip_line_prefix(line: str) -> str:
    return normalize_ocr_amount_signs(LINE_PREFIX_RE.sub("", line.strip()))


def normalize_ocr_amount_signs(line: str) -> str:
    line = re.sub(r"[_\u2014\u2212\s]{0,4}-\s*(?=\d)", " - ", line)
    line = re.sub(r"(?<=\d)\s*\+\s*(?=\d)", " + ", line)
    line = re.sub(r"-(?=\d{1,3}(?:[ \u00a0]\d{3})*[\.,]\d{2})", "- ", line)
    return re.sub(r"\s+", " ", line).strip()


def detect_tbank_movement_reference(lines: list[str]) -> bool:
    joined = " ".join(strip_line_prefix(line) for line in lines[:80])
    if MARKER_RE.search(joined):
        return True
    sample = "\n".join(strip_line_prefix(line) for line in lines)
    hits = sum(1 for line in lines if DATE_TIME_AMOUNT_RE.search(strip_line_prefix(line)))
    return hits >= 5 and ("tinkoff" in sample.lower() or "tbank" in sample.lower() or "tuhbk" in sample.lower())


def extract_tbank_header(lines: list[str]) -> StatementHeader:
    plain = [strip_line_prefix(line) for line in lines]
    header = StatementHeader(debtor_bank_name='АО «ТБанк»')
    for line in plain:
        account_match = ACCOUNT_RE.search(line)
        if account_match and not header.debtor_account_number:
            header.debtor_account_number = account_match.group(1)
    for index, line in enumerate(plain[:40]):
        if not MARKER_RE.search(line):
            continue
        for candidate in plain[index + 1 : index + 12]:
            if DATE_TIME_AMOUNT_RE.search(candidate) or ACCOUNT_RE.fullmatch(candidate.replace(" ", "")):
                continue
            if len(candidate) < 5 or SKIP_LINE_RE.search(candidate):
                continue
            if re.search(r"\d{2}\.\d{2}\.\d{4}", candidate):
                continue
            if re.search(r"(?i)rub|rur|₽|\+\s*\d|\-\s*\d", candidate):
                continue
            if re.match(r"^[\d\s.,+-]+$", candidate):
                continue
            header.debtor_name = candidate.strip()
            break
        break
    return normalize_header_fields(header)


def stitch_fragmented_operation_lines(plain: list[str]) -> list[str]:
    stitched: list[str] = []
    index = 0
    while index < len(plain):
        line = plain[index]
        if index + 1 < len(plain):
            next_line = plain[index + 1]
            if is_date_head_without_amount(line) and TIME_AMOUNT_HEAD_RE.match(next_line):
                date_match = DATE_HEAD_WITHOUT_AMOUNT_RE.match(line)
                if date_match:
                    stitched.append(f"{date_match.group('date')} {next_line}")
                    index += 2
                    continue
        stitched.append(line)
        index += 1
    return stitched


def is_date_head_without_amount(line: str) -> bool:
    date_match = DATE_HEAD_WITHOUT_AMOUNT_RE.match(line)
    if not date_match:
        return False
    if DATE_TIME_AMOUNT_RE.search(line):
        return False
    tail = (date_match.group("tail") or "").strip()
    if not tail:
        return True
    if re.fullmatch(r"[a-zA-Zа-яА-ЯёЁ]{1,4}", tail):
        return True
    return not ORPHAN_AMOUNT_RE.search(line)


def group_tbank_operation_blocks(lines: list[str]) -> list[str]:
    plain = stitch_fragmented_operation_lines([strip_line_prefix(line) for line in lines])
    blocks: list[str] = []
    for line in plain:
        if not line or SKIP_LINE_RE.search(line) or PAGE_NOISE_RE.search(line):
            continue
        if is_transaction_line(line):
            blocks.append(line)
            continue
        if blocks and not is_transaction_line(line):
            blocks[-1] = f"{blocks[-1]}\n{line}"
    return blocks


def is_transaction_line(line: str) -> bool:
    if DATE_TIME_AMOUNT_RE.search(line):
        return True
    if OPERATION_START_RE.search(line) and ORPHAN_AMOUNT_RE.search(line):
        return True
    return False


def parse_tbank_operations_from_lines(lines: list[str]) -> list[StatementOperation]:
    operations: list[StatementOperation] = []
    for block in group_tbank_operation_blocks(lines):
        operation = parse_single_block(block)
        if operation is not None:
            operations.append(finalize_tbank_operation(operation))
    return [op for op in operations if operation_has_value(op)]


def parse_single_block(block: str) -> StatementOperation | None:
    parts = [line.strip() for line in block.split("\n") if line.strip()]
    if not parts:
        return None
    head = parts[0]
    match = DATE_TIME_AMOUNT_RE.search(head) or DATE_TIME_AMOUNT_RE.search(block.replace("\n", " "))
    if match:
        operation = operation_from_match(match)
    else:
        operation = parse_incomplete_rub_block(block)
        if operation is None:
            return None
    tail = " ".join(parts[1:])
    if tail:
        operation.payment_purpose = f"{operation.payment_purpose} {tail}".strip()
    return operation


def parse_incomplete_rub_block(block: str) -> StatementOperation | None:
    collapsed = re.sub(r"\s+", " ", block.replace("\n", " ")).strip()
    head_match = DATE_TIME_RUB_WITHOUT_AMOUNT_RE.search(collapsed)
    if not head_match:
        return None
    amount_match = LOOSE_AMOUNT_IN_TEXT_RE.search(collapsed)
    if not amount_match:
        return None
    sign = head_match.group("sign") or amount_match.group("sign")
    purpose = (head_match.group("purpose") or "").strip()
    amount = amount_match.group("amount")
    operation_date = f"{head_match.group('date')} {head_match.group('time')}".strip()
    debit, credit = split_signed_amount(
        infer_operation_sign(sign, purpose),
        normalize_amount(amount),
    )
    return StatementOperation(
        document_operation_date=operation_date,
        document_date=head_match.group("date"),
        debit_amount=debit,
        credit_amount=credit,
        payment_purpose=purpose,
    )


def infer_operation_sign(sign: str | None, purpose: str) -> str:
    if sign in ("+", "-"):
        return sign
    low = purpose.lower()
    if any(token in low for token in ("popoln", "пополн", "koron", "корон", "nononv", "lononv")):
        return "+"
    return "-"


def operation_from_match(match: re.Match[str]) -> StatementOperation:
    purpose = (match.group("purpose") or "").strip()
    sign = infer_operation_sign(match.group("sign"), purpose)
    amount = normalize_amount(match.group("amount"))
    date = match.group("date")
    time = match.group("time") or ""
    operation_date = f"{date} {time}".strip()
    debit, credit = split_signed_amount(sign, amount)
    return StatementOperation(
        document_operation_date=operation_date,
        document_date=date,
        debit_amount=debit,
        credit_amount=credit,
        payment_purpose=purpose,
    )


def split_signed_amount(sign: str, amount: str) -> tuple[str, str]:
    if sign == "+":
        return "0", amount
    return amount, "0"


def build_canonical_line(operation: StatementOperation) -> str:
    amount = operation.debit_amount if operation.debit_amount not in ("0", "0.00") else operation.credit_amount
    sign = "-" if operation.debit_amount not in ("0", "0.00") else "+"
    return f"{operation.document_operation_date} {sign} {amount} RUB {operation.payment_purpose}".strip()


def finalize_tbank_operation(operation: StatementOperation) -> StatementOperation:
    operation.payment_purpose = re.sub(r"\s+", " ", operation.payment_purpose).strip()
    if operation.debit_amount in ("0", "0.00") and operation.credit_amount in ("0", "0.00"):
        operation = enrich_amounts_from_purpose(operation)
    return operation


def enrich_amounts_from_purpose(operation: StatementOperation) -> StatementOperation:
    purpose = operation.payment_purpose
    match = re.search(
        r"(?P<sign>[+-])\s*(?P<amount>(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)[.,]\d{2})",
        purpose,
    )
    if not match:
        return operation
    debit, credit = split_signed_amount(match.group("sign"), normalize_amount(match.group("amount")))
    operation.debit_amount = debit
    operation.credit_amount = credit
    return operation


def operation_has_value(operation: StatementOperation) -> bool:
    has_amount = operation.debit_amount not in ("0", "0.00") or operation.credit_amount not in (
        "0",
        "0.00",
    )
    return has_amount or len(operation.payment_purpose.strip()) >= 8
