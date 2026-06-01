from __future__ import annotations

import re
from dataclasses import dataclass

from app.formats.tbank_movement_ocr import (
    DATE_TIME_AMOUNT_RE,
    group_tbank_operation_blocks,
    parse_tbank_operations_from_lines,
    strip_line_prefix,
)
from app.formats.tbank_settlement_ocr import (
    line_looks_like_settlement_row,
    parse_settlement_operations_from_lines,
    strip_line_prefix as settlement_strip,
)


@dataclass(frozen=True)
class SourceCoverage:
    ocr_candidate_rows: int
    reparsed_operations: int
    parsed_operations: int
    coverage_ratio: float
    unparsed_samples: tuple[str, ...]


def count_movement_candidates(lines: list[str]) -> int:
    return len(group_tbank_operation_blocks(lines))


def count_settlement_candidates(lines: list[str]) -> int:
    count = 0
    for line in lines:
        plain = settlement_strip(line) if line.startswith("Строка") else line.strip()
        if line_looks_like_settlement_row(plain):
            count += 1
    return count


def count_movement_inline_candidates(lines: list[str]) -> int:
    count = 0
    for line in lines:
        plain = strip_line_prefix(line)
        if DATE_TIME_AMOUNT_RE.search(plain):
            count += 1
    return count


def count_source_candidates(lines: list[str], parse_strategy: str) -> int:
    if parse_strategy.startswith("tbank_settlement"):
        return count_settlement_candidates(lines)
    if parse_strategy.startswith("tbank_movement"):
        blocks = count_movement_candidates(lines)
        inline = count_movement_inline_candidates(lines)
        return max(blocks, inline)
    return 0


def reparsed_operation_count(lines: list[str], parse_strategy: str) -> int:
    if parse_strategy.startswith("tbank_settlement"):
        return len(parse_settlement_operations_from_lines(lines))
    if parse_strategy.startswith("tbank_movement"):
        return len(parse_tbank_operations_from_lines(lines))
    return 0


def find_unparsed_settlement_samples(lines: list[str], limit: int = 15) -> list[str]:
    samples: list[str] = []
    for line in lines:
        plain = settlement_strip(line) if line.startswith("Строка") else line.strip()
        if not line_looks_like_settlement_row(plain):
            continue
        parsed = parse_settlement_operations_from_lines([f"Строка 1: {plain}"])
        if not parsed:
            samples.append(plain[:120])
        if len(samples) >= limit:
            break
    return samples


def build_source_coverage(
    source_lines: list[str],
    parse_strategy: str,
    parsed_operations: int,
) -> SourceCoverage:
    candidates = count_source_candidates(source_lines, parse_strategy)
    reparsed = reparsed_operation_count(source_lines, parse_strategy)
    ratio = parsed_operations / candidates if candidates else 1.0
    samples: tuple[str, ...] = ()
    if parse_strategy.startswith("tbank_settlement") and reparsed < candidates:
        samples = tuple(find_unparsed_settlement_samples(source_lines))
    return SourceCoverage(
        ocr_candidate_rows=candidates,
        reparsed_operations=reparsed,
        parsed_operations=parsed_operations,
        coverage_ratio=min(ratio, 1.0) if candidates else 1.0,
        unparsed_samples=samples,
    )
