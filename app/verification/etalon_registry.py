from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from app.config import SAMPLES_DIR

ETALONS_DIR = SAMPLES_DIR / "etalons"


@dataclass(frozen=True)
class EtalonOperation:
    date: str
    amount: str
    side: str
    keyword: str = ""


@dataclass(frozen=True)
class EtalonCheck:
    date: str
    amount: str
    side: str
    status: str
    sample: str = ""


@dataclass(frozen=True)
class EtalonSuiteResult:
    suite_id: str
    total: int
    passed: int
    failed: int
    checks: tuple[EtalonCheck, ...]


def norm_amount(value: str) -> str:
    try:
        return f"{float(value.replace(' ', '').replace(',', '.')):.2f}"
    except ValueError:
        return value


def load_etalon_suites(pdf_stem: str) -> list[tuple[str, list[EtalonOperation]]]:
    if not ETALONS_DIR.is_dir():
        return []
    suites: list[tuple[str, list[EtalonOperation]]] = []
    for path in sorted(ETALONS_DIR.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        match = payload.get("match")
        if match and not re.search(match, pdf_stem, re.IGNORECASE):
            continue
        operations = [
            EtalonOperation(
                date=item["date"],
                amount=item["amount"],
                side=item["side"],
                keyword=item.get("keyword", ""),
            )
            for item in payload.get("operations", [])
        ]
        if operations:
            suites.append((payload.get("id", path.stem), operations))
    return suites


def check_operations_against_etalon(
    operations: list,
    etalon_ops: list[EtalonOperation],
) -> list[EtalonCheck]:
    checks: list[EtalonCheck] = []
    for etalon in etalon_ops:
        hits = []
        for operation in operations:
            date_text = operation.document_operation_date[:10]
            if etalon.date not in date_text:
                continue
            debit = norm_amount(operation.debit_amount)
            credit = norm_amount(operation.credit_amount)
            target = norm_amount(etalon.amount)
            if etalon.side == "debit" and debit == target:
                hits.append(operation)
            if etalon.side == "credit" and credit == target:
                hits.append(operation)
        if not hits:
            checks.append(EtalonCheck(etalon.date, etalon.amount, etalon.side, "MISS"))
            continue
        keyword_ok = any(
            etalon.keyword.lower() in (operation.payment_purpose or "").lower()
            for operation in hits
        ) if etalon.keyword else True
        wrong_side = False
        if etalon.side == "debit":
            wrong_side = any(norm_amount(operation.credit_amount) == norm_amount(etalon.amount) for operation in hits)
        else:
            wrong_side = any(norm_amount(operation.debit_amount) == norm_amount(etalon.amount) for operation in hits)
        if keyword_ok and not wrong_side:
            status = "OK"
        elif wrong_side:
            status = "SWAPPED"
        else:
            status = "AMT_ONLY"
        sample = hits[0].payment_purpose[:60] if hits else ""
        checks.append(EtalonCheck(etalon.date, etalon.amount, etalon.side, status, sample))
    return checks


def run_etalon_suites(pdf_stem: str, operations: list) -> list[EtalonSuiteResult]:
    results: list[EtalonSuiteResult] = []
    for suite_id, etalon_ops in load_etalon_suites(pdf_stem):
        checks = check_operations_against_etalon(operations, etalon_ops)
        passed = sum(1 for check in checks if check.status == "OK")
        failed = len(checks) - passed
        results.append(
            EtalonSuiteResult(
                suite_id=suite_id,
                total=len(checks),
                passed=passed,
                failed=failed,
                checks=tuple(checks),
            )
        )
    return results
