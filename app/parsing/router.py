from __future__ import annotations

from enum import Enum

from app.formats.tbank_movement_ocr import detect_tbank_movement_reference
from app.formats.tbank_settlement_ocr import detect_tbank_settlement_statement


class ParseRoute(str, Enum):
    SETTLEMENT = "settlement"
    MOVEMENT = "movement"
    GENERIC = "generic"
    CASCADE = "cascade"


def resolve_parse_route(lines: list[str], parse_mode: str) -> ParseRoute:
    mode = (parse_mode or "auto").strip().lower()
    if mode == "cascade":
        return ParseRoute.CASCADE
    if mode == "generic_only":
        return ParseRoute.GENERIC
    if mode == "structured_only":
        if detect_tbank_settlement_statement(lines):
            return ParseRoute.SETTLEMENT
        if detect_tbank_movement_reference(lines):
            return ParseRoute.MOVEMENT
        return ParseRoute.CASCADE
    if detect_tbank_settlement_statement(lines):
        return ParseRoute.SETTLEMENT
    if detect_tbank_movement_reference(lines):
        return ParseRoute.MOVEMENT
    return ParseRoute.CASCADE
