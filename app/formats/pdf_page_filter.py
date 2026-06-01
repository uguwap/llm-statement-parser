from __future__ import annotations

import re
from dataclasses import dataclass

from app.formats.tbank_settlement_ocr import line_looks_like_settlement_row

STATEMENT_TITLE_RE = re.compile(
    r"(?:bb[iu]nuc|выписк)[аы]?\s+по\s+"
    r"(?:pacue|расчё?т)[а-яa-z]*\s+"
    r"(?:cue|счё?т)",
    re.IGNORECASE,
)
TABLE_HEADER_RE = re.compile(
    r"(?:nposeg|провед)|(?:ge6et|дебет)|(?:kpea?u?|кредит)|"
    r"(?:Ha3H|назнач)|(?:octa?tok|остаток).*(?:hay|нач)",
    re.IGNORECASE,
)
COVER_LETTER_RE = re.compile(
    r"(?:B\s*oTBeT|в\s*ответ)\s*Ha|(?:3anpoc|запрос)|"
    r"(?:BpemeHH|временн).*(?:ynpaB|управ)|"
    r"(?:Vcx|Исх)\.\s*N|coobs?uaeT|сообщает",
    re.IGNORECASE,
)
PRODUCT_APPENDIX_RE = re.compile(
    r"(?:npum|прим)ечан.*(?:npony|продукт)|"
    r"(?:npony|продукт).*(?:6aH|банк)|"
    r"^\s*1\.?\s*Pacue|^\s*1\.?\s*Расч",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PageRange:
    start_page: int
    end_page: int
    skipped_prefix: int
    skipped_suffix: int

    def to_meta_lines(self) -> list[str]:
        return [
            f"start_page={self.start_page}",
            f"end_page={self.end_page}",
            f"skipped_prefix_pages={self.skipped_prefix}",
            f"skipped_suffix_pages={self.skipped_suffix}",
        ]


@dataclass(frozen=True)
class PageSignals:
    statement_title: bool
    table_header: bool
    cover_letter: bool
    product_appendix: bool
    transaction_rows: int


def count_settlement_rows_in_text(text: str) -> int:
    return sum(1 for line in text.splitlines() if line_looks_like_settlement_row(line))


def score_page_text(text: str) -> PageSignals:
    plain = re.sub(r"\s+", " ", text)
    rows = count_settlement_rows_in_text(text)
    return PageSignals(
        statement_title=bool(STATEMENT_TITLE_RE.search(plain)),
        table_header=bool(TABLE_HEADER_RE.search(plain)),
        cover_letter=bool(COVER_LETTER_RE.search(plain)),
        product_appendix=bool(PRODUCT_APPENDIX_RE.search(plain)),
        transaction_rows=rows,
    )


def is_statement_table_page(signals: PageSignals) -> bool:
    if signals.transaction_rows >= 2:
        return True
    if signals.transaction_rows >= 1 and signals.table_header and not signals.cover_letter:
        return True
    if signals.statement_title and signals.table_header and not signals.cover_letter:
        return True
    return False


def should_skip_non_transaction_page(signals: PageSignals) -> bool:
    if signals.transaction_rows >= 1:
        return False
    if is_statement_table_page(signals):
        return False
    if signals.cover_letter and signals.transaction_rows == 0:
        return True
    if signals.product_appendix and signals.transaction_rows == 0:
        return True
    if signals.statement_title and not signals.table_header and signals.transaction_rows == 0:
        return True
    return False


def find_statement_page_range(page_texts: list[str], total_pages: int | None = None) -> PageRange:
    total = total_pages if total_pages is not None else len(page_texts)
    if total == 0:
        return PageRange(1, 0, 0, 0)

    start_index = 0
    for index, text in enumerate(page_texts):
        signals = score_page_text(text)
        if is_statement_table_page(signals):
            start_index = index
            break
    else:
        for index, text in enumerate(page_texts):
            signals = score_page_text(text)
            if is_statement_table_page(signals):
                start_index = index
                break

    end_index = total - 1
    trailing = 0
    probed_len = len(page_texts)
    for index in range(min(total, probed_len) - 1, start_index, -1):
        signals = score_page_text(page_texts[index])
        if should_skip_non_transaction_page(signals):
            trailing += 1
            end_index = index - 1
        elif signals.transaction_rows >= 1:
            break

    if end_index < start_index:
        end_index = total - 1
        trailing = 0

    return PageRange(
        start_page=start_index + 1,
        end_page=end_index + 1,
        skipped_prefix=start_index,
        skipped_suffix=max(0, total - end_index - 1),
    )
