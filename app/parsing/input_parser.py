from __future__ import annotations

import re
from dataclasses import dataclass

OPERATION_MARKERS = (
    "дата",
    "сумма",
    "дебет",
    "кредит",
    "назначение",
    "инн",
    "счет",
    "счёт",
    "операц",
    "п/п",
    "№",
)

HEADER_MARKERS = (
    "выписк",
    "клиент",
    "счет",
    "счёт",
    "инн",
    "банк",
    "период",
    "остаток",
    "валют",
)


@dataclass(frozen=True)
class ParsedInput:
    header_text: str
    operations_text: str
    header_lines: list[str]
    operation_lines: list[str]
    batches: list[str]


def split_header_and_operations(lines: list[str]) -> tuple[list[str], list[str]]:
    if not lines:
        return [], []
    split_idx = detect_operations_start(lines)
    header_lines = lines[:split_idx]
    operation_lines = lines[split_idx:]
    if not operation_lines:
        return lines, []
    return header_lines, operation_lines


def detect_operations_start(lines: list[str]) -> int:
    table_header_hits = 0
    for idx, line in enumerate(lines):
        low = line.lower()
        if "п/п" in low and ("дебет" in low or "кредит" in low):
            return max(0, idx)
        if "дата" in low and ("дебет" in low or "кредит" in low or "сумма" in low):
            table_header_hits += 1
            if table_header_hits >= 1:
                return max(0, idx)
    for idx, line in enumerate(lines):
        if looks_like_operation_line(line):
            return max(0, idx - 1)
    for idx, line in enumerate(lines):
        low = line.lower()
        if any(marker in low for marker in HEADER_MARKERS) and idx < len(lines) - 3:
            continue
    return min(20, len(lines))


def looks_like_operation_line(line: str) -> bool:
    low = line.lower()
    has_date = bool(re.search(r"\b\d{2}[./]\d{2}[./]\d{2,4}\b", low))
    has_amount = bool(re.search(r"\b\d{1,3}(?:[ \u00a0]\d{3})*[.,]\d{2}\b", low))
    has_account = bool(re.search(r"\b[245]\d{19}\b", re.sub(r"\D", "", line)))
    marker = any(m in low for m in OPERATION_MARKERS)
    return (has_date and has_amount) or (has_date and has_account) or (has_amount and marker)


def build_batches(lines: list[str], batch_size: int) -> list[str]:
    if not lines:
        return []
    batches: list[str] = []
    for start in range(0, len(lines), batch_size):
        chunk = lines[start : start + batch_size]
        batches.append("\n".join(chunk))
    return batches


def parse_numbered_lines(lines: list[str], batch_size: int) -> ParsedInput:
    header_lines, operation_lines = split_header_and_operations(lines)
    header_text = "\n".join(header_lines)
    operations_text = "\n".join(operation_lines)
    batches = build_batches(operation_lines, batch_size)
    return ParsedInput(
        header_text=header_text,
        operations_text=operations_text,
        header_lines=header_lines,
        operation_lines=operation_lines,
        batches=batches,
    )
