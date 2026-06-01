from __future__ import annotations

import re
from collections import defaultdict

from app.formats.tbank_movement_ocr import DATE_TIME_AMOUNT_RE

ROW_Y_TOLERANCE = 14
MONEY_FRAGMENT_RE = re.compile(
    r"^(?:(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)[.,]\d{2}|\d{1,3})$"
)
SIGN_TOKEN_RE = re.compile(r"^[+\-−–—]$")


def keep_ocr_token(cell: str, confidence: int) -> bool:
    if confidence != 0:
        return True
    if MONEY_FRAGMENT_RE.fullmatch(cell.replace(" ", "")) or MONEY_FRAGMENT_RE.fullmatch(cell):
        return True
    if SIGN_TOKEN_RE.fullmatch(cell):
        return True
    return False


def extract_page_rows_from_image(image: object, lang: str) -> list[str]:
    try:
        import pytesseract
        from pytesseract import Output
    except ImportError as exc:
        raise RuntimeError("pytesseract required") from exc

    data = pytesseract.image_to_data(
        image,
        lang=lang,
        config="--psm 6",
        output_type=Output.DICT,
    )
    buckets: dict[int, list[tuple[int, str]]] = defaultdict(list)
    for index, text in enumerate(data["text"]):
        cell = (text or "").strip()
        if not cell:
            continue
        try:
            confidence = int(float(data["conf"][index]))
        except (ValueError, TypeError):
            confidence = -1
        if not keep_ocr_token(cell, confidence):
            continue
        top = int(data["top"][index])
        left = int(data["left"][index])
        bucket = round(top / ROW_Y_TOLERANCE) * ROW_Y_TOLERANCE
        buckets[bucket].append((left, cell))

    lines: list[str] = []
    for bucket in sorted(buckets):
        row_text = " ".join(cell for _, cell in sorted(buckets[bucket], key=lambda item: item[0]))
        row_text = re.sub(r"\s+", " ", row_text).strip()
        if row_text:
            lines.append(row_text)
    return lines


def score_operation_lines(lines: list[str]) -> int:
    return sum(1 for line in lines if DATE_TIME_AMOUNT_RE.search(line))
