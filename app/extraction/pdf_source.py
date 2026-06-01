from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pdfplumber

from app.formats.pdf_page_filter import (
    PageRange,
    find_statement_page_range,
    score_page_text,
    should_skip_non_transaction_page,
)
from app.formats.page_text_probe import probe_page_plain_texts

if TYPE_CHECKING:
    from PIL import Image as PilImage


@dataclass(frozen=True)
class PdfTextExtraction:
    mode: str
    pages: int
    lines: list[str]
    char_count: int
    ocr_rotation_degrees: int = 0
    ocr_layout: str = "plain"
    page_range: PageRange | None = None
    skipped_pages: tuple[int, ...] = ()


def extract_pdf_lines(path: Path, ocr_lang: str, ocr_dpi: int) -> PdfTextExtraction:
    total_pages = _page_count(path)
    probe_dpi = 150 if total_pages > 30 else min(120, ocr_dpi)
    probe_limit = min(total_pages, 45) if total_pages > 30 else total_pages
    page_texts, _rotation = probe_page_plain_texts(
        path,
        ocr_lang,
        probe_dpi,
        0,
        render_page_image,
        apply_ocr_rotation,
        detect_ocr_rotation_degrees,
        max_pages=probe_limit,
    )
    page_range = find_statement_page_range(page_texts, total_pages=total_pages)
    skipped_pages = collect_skipped_pages(page_texts, page_range, total_pages)

    text_lines = extract_text_layer_lines(path, page_range, skipped_pages)
    if text_lines and sum(len(line) for line in text_lines) >= 80:
        return PdfTextExtraction(
            mode="text_layer",
            pages=_page_count(path),
            lines=text_lines,
            char_count=sum(len(line) for line in text_lines),
            page_range=page_range,
            skipped_pages=skipped_pages,
        )

    ocr_lines, rotation, layout = extract_ocr_lines(
        path,
        lang=ocr_lang,
        dpi=ocr_dpi,
        page_range=page_range,
        page_texts_probe=page_texts,
        skipped_pages=skipped_pages,
    )
    return PdfTextExtraction(
        mode="ocr",
        pages=_page_count(path),
        lines=ocr_lines,
        char_count=sum(len(line) for line in ocr_lines),
        ocr_rotation_degrees=rotation,
        ocr_layout=layout,
        page_range=page_range,
        skipped_pages=skipped_pages,
    )


def collect_skipped_pages(
    page_texts: list[str],
    page_range: PageRange,
    total_pages: int,
) -> tuple[int, ...]:
    skipped: list[int] = []
    probed_end = min(page_range.end_page, len(page_texts))
    for index in range(page_range.start_page - 1, probed_end):
        signals = score_page_text(page_texts[index])
        if should_skip_non_transaction_page(signals):
            skipped.append(index + 1)
    prefix = list(range(1, page_range.start_page))
    suffix = list(range(page_range.end_page + 1, total_pages + 1))
    return tuple(sorted(set(prefix + suffix + skipped)))


def _page_count(path: Path) -> int:
    with pdfplumber.open(path) as pdf:
        return len(pdf.pages)


def extract_text_layer_lines(
    path: Path,
    page_range: PageRange,
    skipped_pages: tuple[int, ...],
) -> list[str]:
    numbered: list[str] = []
    line_no = 1
    with pdfplumber.open(path) as pdf:
        for page_index, page in enumerate(pdf.pages):
            page_number = page_index + 1
            if page_number < page_range.start_page or page_number > page_range.end_page:
                continue
            if page_number in skipped_pages:
                continue
            text = page.extract_text() or ""
            for raw in text.splitlines():
                cell = raw.strip()
                if not cell:
                    continue
                numbered.append(f"Строка {line_no}: [стр.{page_number}] {cell}")
                line_no += 1
    return numbered


def detect_ocr_rotation_degrees(image: PilImage.Image) -> int:
    try:
        import pytesseract
    except ImportError:
        return 0
    try:
        osd = pytesseract.image_to_osd(image)
    except Exception:
        return 0
    match = re.search(r"Rotate:\s*(\d+)", osd)
    if not match:
        return 0
    degrees = int(match.group(1))
    if degrees not in (0, 90, 180, 270):
        return 0
    return degrees


def apply_ocr_rotation(image: PilImage.Image, clockwise_degrees: int) -> PilImage.Image:
    if clockwise_degrees == 0:
        return image
    return image.rotate(-clockwise_degrees, expand=True)


def render_page_image(page: object, scale: float) -> PilImage.Image:
    import fitz
    from PIL import Image

    matrix = fitz.Matrix(scale, scale)
    pix = page.get_pixmap(matrix=matrix, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def extract_ocr_lines(
    path: Path,
    lang: str,
    dpi: int,
    page_range: PageRange,
    page_texts_probe: list[str],
    skipped_pages: tuple[int, ...],
) -> tuple[list[str], int, str]:
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("pymupdf is required for OCR rendering") from exc
    try:
        import pytesseract
    except ImportError as exc:
        raise RuntimeError("pytesseract and Pillow are required for OCR") from exc

    from app.formats.tbank_ocr_rows import extract_page_rows_from_image, score_operation_lines
    from app.formats.tbank_settlement_ocr import detect_tbank_settlement_statement

    force_plain = prefer_settlement_plain_layout(
        page_texts_probe,
        page_range,
        skipped_pages,
    )
    numbered: list[str] = []
    line_no = 1
    rotation_degrees = 0
    layout = "settlement_plain" if force_plain else "plain"
    doc = fitz.open(path)
    try:
        scale = dpi / 72.0
        for page_index in range(len(doc)):
            page_number = page_index + 1
            if page_number < page_range.start_page or page_number > page_range.end_page:
                continue
            if page_number in skipped_pages:
                continue
            page = doc.load_page(page_index)
            image = render_page_image(page, scale)
            if page_index == 0:
                rotation_degrees = detect_ocr_rotation_degrees(image)
            image = apply_ocr_rotation(image, rotation_degrees)
            plain_lines: list[str] = []
            text = pytesseract.image_to_string(image, lang=lang) or ""
            for raw in text.splitlines():
                cell = raw.strip()
                if cell:
                    plain_lines.append(cell)
            row_lines = extract_page_rows_from_image(image, lang)
            page_lines = plain_lines
            if force_plain:
                page_lines = plain_lines
            elif score_operation_lines(row_lines) > score_operation_lines(plain_lines):
                page_lines = row_lines
                layout = "row_cluster"
            for cell in page_lines:
                numbered.append(f"Строка {line_no}: [стр.{page_number}] {cell}")
                line_no += 1
    finally:
        doc.close()
    if not numbered:
        raise RuntimeError(
            "OCR returned no text. Install Tesseract with Russian language pack "
            "(Windows: https://github.com/UB-Mannheim/tesseract/wiki) and ensure "
            "tesseract is on PATH."
        )
    return numbered, rotation_degrees, layout


def prefer_settlement_plain_layout(
    page_texts_probe: list[str],
    page_range: PageRange,
    skipped_pages: tuple[int, ...],
) -> bool:
    from app.formats.tbank_settlement_ocr import detect_tbank_settlement_statement

    sample_lines: list[str] = []
    for index in range(page_range.start_page - 1, min(page_range.end_page, page_range.start_page + 7)):
        page_number = index + 1
        if page_number in skipped_pages:
            continue
        for line in page_texts_probe[index].splitlines():
            cell = line.strip()
            if cell:
                sample_lines.append(f"Строка {len(sample_lines) + 1}: [стр.{page_number}] {cell}")
    return detect_tbank_settlement_statement(sample_lines)
