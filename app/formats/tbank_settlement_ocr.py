from __future__ import annotations

import re

from app.data_normalizer import normalize_amount, normalize_header_fields
from app.models import StatementHeader, StatementOperation

LINE_PREFIX_RE = re.compile(
    r"^Строка\s+\d+:\s*(?:\[стр\.\d+\]\s*)?",
    re.IGNORECASE,
)

MARKER_RE = re.compile(
    r"(?:bb[iu]nuc|выписк).*(?:pacue|расчё?т)|"
    r"pacue[tт]ho.*cue|расчётн.*счёт",
    re.IGNORECASE,
)
ACCOUNT_RE = re.compile(r"\b(407\d{17})\b")
STATEMENT_TITLE_RE = re.compile(
    r"(?:bb[iu]nuc|выписк).*(?:pacue|расчё?т).*(?:cue|счёт)",
    re.IGNORECASE,
)
CLIENT_LABEL_RE = re.compile(
    r"(?:Knuen|Kamen|Клиент)\s*:\s*(.+)$",
    re.IGNORECASE,
)
CLIENT_OOO_RE = re.compile(
    r"(?:ООО|OOO|000)\s*[\"«]?\s*([A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9\s\.\-]{1,60}?)\s*[\"»]?",
    re.IGNORECASE,
)
HEADER_INN_RE = re.compile(
    r"(?:WH[HН]|VHH|ИНН)\s*:?\s*(\d{10})\b",
    re.IGNORECASE,
)
ACCOUNT_LABEL_RE = re.compile(
    r"(?:Pacue|Расчё?т)[a-zA-Zа-яА-Я]*\s*(?:cue|счё?т)\s*:?\s*(\d{20})",
    re.IGNORECASE,
)

DATE_IN_LINE_RE = re.compile(r"\d{2}\.\d{2}\.\d{4}")
COMMA_AMOUNT_RE = re.compile(
    r"(?<!\d)(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+),\d{2}(?!\d)"
)

SETTLEMENT_ROW_PREFIX_RE = re.compile(
    r"^(?:(?P<row>\d+)\s+)?"
    r"(?P<date>\d{2}\.\d{2}\.\d{4})\s+"
    r"(?P<doc>\d{1,12})\s+"
    r"(?P<bik>04\d{7})\s+"
    r"(?P<account>\d{15,22})\s+",
    re.IGNORECASE,
)
TYPE_BEFORE_AMOUNTS_RE = re.compile(r"\s(01|O1|\d{2})$", re.IGNORECASE)

PERIOD_LINE_RE = re.compile(
    r"(?:nepu|пери|period).*(?:\s+c\s+|\s+с\s+)\d{2}\.\d{2}\.\d{4}",
    re.IGNORECASE,
)
BALANCE_OR_SUMMARY_RE = re.compile(
    r"(?:OctaTok|остат|O6opor|оборот|3a\s+(?:feHb|день)|Ha\s+Ha4|Ha\s+KoH|"
    r"nepwoga|Koppecn|корресп|nposeg|провед|Homep\s+goK|fata\s+Homep)",
    re.IGNORECASE,
)
SKIP_LINE_RE = re.compile(
    r"^(?:Koppec|корресп|Octa|остат|Homep|номер|nposeg|провед|"
    r"Slip|GLI|page|/150|/73|\d+/\d+$|eeeee+|—_+)",
    re.IGNORECASE,
)

PURPOSE_OCR_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bOnnata\b", re.I), "Оплата"),
    (re.compile(r"\bonnata\b"), "оплата"),
    (re.compile(r"\bBo3spat\b", re.I), "Возврат"),
    (re.compile(r"\bBbIpyuKu\b", re.I), "Выручки"),
    (re.compile(r"\bB3HOC\b", re.I), "Взнос"),
    (re.compile(r"\bHeNCNonb30BaH", re.I), "Неиспользован"),
    (re.compile(r"\bnogoTyeTH", re.I), "подотчетн"),
    (re.compile(r"\bHOC\b"), "НДС"),
    (re.compile(r"\bH{1,2}IC\b", re.I), "НДС"),
    (re.compile(r"\bcuety\b", re.I), "счету"),
    (re.compile(r"\bcuéty\b", re.I), "счету"),
    (re.compile(r"\bno\s+cue", re.I), "по счету"),
    (re.compile(r"\b3a\s+", re.I), "за "),
    (re.compile(r"\bOT\b"), "от"),
    (re.compile(r"\bN[°№]\s*"), "№ "),
)


def strip_line_prefix(line: str) -> str:
    return LINE_PREFIX_RE.sub("", line.strip())


def normalize_comma_amount(value: str) -> str:
    cleaned = value.replace("\u00a0", " ").strip()
    if re.fullmatch(r"\d{4,}", cleaned):
        if len(cleaned) > 6:
            rubles = cleaned[:-2]
            kopecks = cleaned[-2:]
            cleaned = f"{rubles},{kopecks}"
        else:
            cleaned = f"{cleaned},00"
    return normalize_amount(cleaned.replace(" ", "").replace(",", "."))


def count_settlement_transaction_rows(lines: list[str]) -> int:
    count = 0
    for line in lines:
        plain = strip_line_prefix(line) if line.startswith("Строка") else line.strip()
        if line_looks_like_settlement_row(plain):
            count += 1
    return count


def detect_tbank_settlement_statement(lines: list[str]) -> bool:
    plain_lines = [strip_line_prefix(line) for line in lines]
    joined = " ".join(plain_lines[:120])
    if not MARKER_RE.search(joined):
        sample = "\n".join(plain_lines)
        if not MARKER_RE.search(sample):
            return False
    return count_settlement_transaction_rows(plain_lines) >= 3


def normalize_client_name(raw: str) -> str:
    text = raw.strip()
    if re.match(r"^(?:ООО|OOO|000)\b", text, re.IGNORECASE):
        name = re.sub(r"^(?:ООО|OOO|000)\s*", "", text, flags=re.IGNORECASE)
        name = name.strip().strip("\"«»'""\u201c\u201d")
        return f'ООО "{name}"'
    return text


def extract_statement_header_zone(lines: list[str], limit: int = 280) -> list[str]:
    plain = [strip_line_prefix(line) for line in lines[:limit]]
    zone: list[str] = []
    capture = False
    for line in plain:
        if STATEMENT_TITLE_RE.search(line):
            capture = True
        if capture:
            zone.append(line)
            if len(zone) >= 35:
                break
    if zone:
        return zone
    return plain[:40]


def extract_settlement_header(lines: list[str]) -> StatementHeader:
    header = StatementHeader(debtor_bank_name='АО «ТБанк»', currency_code="643")
    zone = extract_statement_header_zone(lines)
    joined = "\n".join(zone)
    account_label = ACCOUNT_LABEL_RE.search(joined)
    if account_label:
        header.debtor_account_number = account_label.group(1)
    else:
        account_match = ACCOUNT_RE.search(joined)
        if account_match:
            header.debtor_account_number = account_match.group(1)
    inn_match = HEADER_INN_RE.search(joined)
    if inn_match:
        header.debtor_inn = inn_match.group(1)
    for line in zone:
        client_match = CLIENT_LABEL_RE.search(line)
        if client_match:
            name = normalize_client_name(client_match.group(1))
            if len(name) >= 3:
                header.debtor_name = name
                break
    if not header.debtor_name:
        for line in zone:
            if CLIENT_OOO_RE.search(line):
                header.debtor_name = normalize_client_name(line.strip())
                break
    return normalize_header_fields(header)


def is_noise_line(cell: str) -> bool:
    if not cell or len(cell) < 2:
        return True
    if SKIP_LINE_RE.search(cell):
        return True
    if PERIOD_LINE_RE.search(cell):
        return True
    if BALANCE_OR_SUMMARY_RE.search(cell):
        return True
    return False


def line_looks_like_settlement_row(line: str) -> bool:
    return parse_settlement_row(line) is not None


def repair_purpose_ocr(text: str) -> str:
    result = text
    for pattern, replacement in PURPOSE_OCR_FIXES:
        result = pattern.sub(replacement, result)
    return re.sub(r"\s+", " ", result).strip()


def parse_settlement_row(line: str) -> StatementOperation | None:
    cell = re.sub(r"\s+", " ", line).strip()
    if is_noise_line(cell):
        return None
    prefix = SETTLEMENT_ROW_PREFIX_RE.match(cell)
    if prefix is None:
        return None
    amounts = COMMA_AMOUNT_RE.findall(cell)
    if len(amounts) < 2:
        return None
    credit_raw = amounts[-1]
    debit_raw = amounts[-2]
    debit = normalize_comma_amount(debit_raw)
    credit = normalize_comma_amount(credit_raw)
    if debit not in ("0", "0.00") and credit not in ("0", "0.00"):
        return None
    amount_start = cell.rfind(debit_raw)
    before_amounts = cell[:amount_start].rstrip()
    if not TYPE_BEFORE_AMOUNTS_RE.search(before_amounts):
        return None
    credit_start = cell.rfind(credit_raw)
    purpose = repair_purpose_ocr(cell[credit_start + len(credit_raw) :].strip())
    if not purpose:
        type_end = TYPE_BEFORE_AMOUNTS_RE.search(before_amounts)
        if type_end:
            purpose = repair_purpose_ocr(before_amounts[prefix.end() : type_end.start()].strip())
    return StatementOperation(
        document_operation_date=prefix.group("date"),
        document_date=prefix.group("date"),
        document_number=prefix.group("doc"),
        debit_amount=debit,
        credit_amount=credit,
        payment_purpose=purpose,
    )


def is_purpose_continuation(line: str) -> bool:
    cell = re.sub(r"\s+", " ", line).strip()
    if is_noise_line(cell):
        return False
    if line_looks_like_settlement_row(cell):
        return False
    if DATE_IN_LINE_RE.search(cell) and COMMA_AMOUNT_RE.search(cell):
        return False
    return len(cell) >= 2


def merge_purpose_parts(existing: str, extra: str) -> str:
    extra_clean = repair_purpose_ocr(extra.strip())
    if not extra_clean:
        return existing
    if not existing:
        return extra_clean
    if extra_clean.startswith((".", ",", ";")):
        return repair_purpose_ocr(existing + extra_clean)
    return repair_purpose_ocr(f"{existing} {extra_clean}")


def parse_settlement_operations_from_lines(lines: list[str]) -> list[StatementOperation]:
    operations: list[StatementOperation] = []
    pending: StatementOperation | None = None

    for line in lines:
        plain = strip_line_prefix(line)
        operation = parse_settlement_row(plain)
        if operation is not None:
            if pending is not None:
                operations.append(pending)
            pending = operation
            continue
        if pending is not None and is_purpose_continuation(plain):
            pending.payment_purpose = merge_purpose_parts(
                pending.payment_purpose,
                plain,
            )
            continue
        if pending is not None:
            operations.append(pending)
            pending = None

    if pending is not None:
        operations.append(pending)
    return operations
