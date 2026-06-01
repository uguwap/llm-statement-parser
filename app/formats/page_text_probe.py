from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image as PilImage


def probe_page_plain_texts(
    path: Path,
    lang: str,
    dpi: int,
    rotation_degrees: int,
    render_page_image,
    apply_ocr_rotation,
    detect_ocr_rotation_degrees,
    max_pages: int | None = None,
) -> tuple[list[str], int]:
    import fitz
    import pytesseract

    doc = fitz.open(path)
    texts: list[str] = []
    rotation = 0
    try:
        scale = dpi / 72.0
        limit = len(doc) if max_pages is None else min(len(doc), max_pages)
        for page_index in range(limit):
            page = doc.load_page(page_index)
            image = render_page_image(page, scale)
            if page_index == 0:
                rotation = detect_ocr_rotation_degrees(image)
            image = apply_ocr_rotation(image, rotation)
            text = pytesseract.image_to_string(image, lang=lang) or ""
            texts.append(text)
    finally:
        doc.close()
    return texts, rotation
