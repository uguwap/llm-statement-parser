from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.models import StatementHeader, StatementOperation
from app.verification.etalon_registry import EtalonSuiteResult, run_etalon_suites
from app.verification.operation_quality import assess_header_quality, assess_operation_quality
from app.verification.source_coverage import SourceCoverage, build_source_coverage

COVERAGE_WARN = 0.92
COVERAGE_FAIL = 0.85


@dataclass
class VerificationReport:
    status: str
    issues: list[str] = field(default_factory=list)
    coverage: SourceCoverage | None = None
    quality_debit_total: float = 0.0
    quality_credit_total: float = 0.0
    etalon_suites: list[EtalonSuiteResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "issues": self.issues,
            "coverage": None
            if self.coverage is None
            else {
                "ocr_candidate_rows": self.coverage.ocr_candidate_rows,
                "reparsed_operations": self.coverage.reparsed_operations,
                "parsed_operations": self.coverage.parsed_operations,
                "coverage_ratio": round(self.coverage.coverage_ratio, 4),
                "unparsed_samples": list(self.coverage.unparsed_samples),
            },
            "debit_total": round(self.quality_debit_total, 2),
            "credit_total": round(self.quality_credit_total, 2),
            "etalon_suites": [
                {
                    "suite_id": suite.suite_id,
                    "passed": suite.passed,
                    "failed": suite.failed,
                    "total": suite.total,
                }
                for suite in self.etalon_suites
            ],
        }

    def format_text(self) -> str:
        lines = [f"verification_status={self.status}"]
        for issue in self.issues:
            lines.append(f"issue={issue}")
        if self.coverage is not None:
            lines.append(
                f"coverage: {self.coverage.parsed_operations}/"
                f"{self.coverage.ocr_candidate_rows} "
                f"({self.coverage.coverage_ratio:.1%})"
            )
            lines.append(
                f"reparsed_from_source={self.coverage.reparsed_operations} "
                f"pipeline={self.coverage.parsed_operations}"
            )
            for sample in self.coverage.unparsed_samples[:10]:
                lines.append(f"unparsed_ocr_sample: {sample}")
        lines.append(f"debit_total={self.quality_debit_total:.2f}")
        lines.append(f"credit_total={self.quality_credit_total:.2f}")
        for suite in self.etalon_suites:
            lines.append(f"etalon[{suite.suite_id}]: {suite.passed}/{suite.total} OK")
            for check in suite.checks:
                if check.status != "OK":
                    lines.append(
                        f"  {check.date} {check.amount} {check.side}: "
                        f"{check.status} | {check.sample}"
                    )
        return "\n".join(lines) + "\n"


def run_post_verification(
    source_lines: list[str],
    parse_strategy: str,
    operations: list[StatementOperation],
    header: StatementHeader,
    pdf_stem: str,
) -> VerificationReport:
    issues: list[str] = []
    coverage = build_source_coverage(source_lines, parse_strategy, len(operations))
    quality = assess_operation_quality(operations)
    issues.extend(assess_header_quality(header))

    if coverage.ocr_candidate_rows == 0 and len(operations) == 0:
        issues.append("no_operations")
    elif coverage.ocr_candidate_rows > 0:
        if coverage.coverage_ratio < COVERAGE_FAIL:
            issues.append("low_ocr_coverage")
        elif coverage.coverage_ratio < COVERAGE_WARN:
            issues.append("warn_ocr_coverage")
        if (
            coverage.reparsed_operations != len(operations)
            and "+llm_normalize" not in parse_strategy
        ):
            issues.append("pipeline_reparse_mismatch")

    if quality.both_sides_positive:
        issues.append(f"both_sides_positive={quality.both_sides_positive}")
    if quality.empty_purpose:
        issues.append(f"empty_purpose={quality.empty_purpose}")
    if quality.duplicate_keys:
        issues.append(f"duplicate_keys={quality.duplicate_keys}")

    etalon_suites = run_etalon_suites(pdf_stem, operations)
    for suite in etalon_suites:
        if suite.failed:
            issues.append(f"etalon_failed:{suite.suite_id}:{suite.failed}")

    status = "PASS"
    if any(
        issue.startswith(("low_ocr_coverage", "no_operations", "pipeline_reparse_mismatch"))
        or issue.startswith("etalon_failed:")
        for issue in issues
    ):
        status = "FAIL"
    elif issues:
        status = "WARN"

    return VerificationReport(
        status=status,
        issues=issues,
        coverage=coverage,
        quality_debit_total=quality.debit_total,
        quality_credit_total=quality.credit_total,
        etalon_suites=etalon_suites,
    )


def verify_from_run_dir(run_dir: Path, operations: list[StatementOperation] | None = None) -> VerificationReport:
    source_path = run_dir / "source_lines.txt"
    strategy_path = run_dir / "parse_strategy.txt"
    if not source_path.is_file():
        raise FileNotFoundError(str(source_path))
    source_lines = source_path.read_text(encoding="utf-8").splitlines()
    parse_strategy = (
        strategy_path.read_text(encoding="utf-8").strip()
        if strategy_path.is_file()
        else "unknown"
    )
    if operations is None:
        operations = []
    header = StatementHeader()
    return run_post_verification(
        source_lines,
        parse_strategy,
        operations,
        header,
        run_dir.name.removeprefix("run_"),
    )


def write_verification_report(logs_dir: Path | str, report: VerificationReport) -> Path:
    base = Path(logs_dir)
    report_path = base / "verification_report.txt"
    report_path.write_text(report.format_text(), encoding="utf-8")
    json_path = base / "verification_report.json"
    import json

    json_path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report_path
