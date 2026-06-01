from __future__ import annotations

from dataclasses import dataclass, field

from app.core.models import StatementHeader, StatementOperation


@dataclass
class ClassifyResult:
    layout_family: str
    amount_pattern: str
    operations_hint: str
    header_present: bool
    risks: list[str] = field(default_factory=list)


@dataclass
class CascadeResult:
    header: StatementHeader
    operations: list[StatementOperation]
    parse_strategy: str
    classify: ClassifyResult
    warnings: list[str] = field(default_factory=list)
    repair_rounds: int = 0
