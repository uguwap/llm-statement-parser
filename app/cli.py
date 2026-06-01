from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.config import OUTPUT_DIR
from app.pipeline import StatementLlmPipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="LLM-парсер сканов банковских выписок → Excel для excel-statement-parser",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    parse_cmd = sub.add_parser("parse", help="Распарсить PDF (текстовый слой или OCR)")
    parse_cmd.add_argument(
        "input",
        type=Path,
        help="PDF: путь, имя файла из inbox/ или samples/",
    )
    parse_cmd.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help=f"XLSX (по умолчанию {OUTPUT_DIR.name}/<имя>.xlsx)",
    )
    probe_cmd = sub.add_parser("probe", help="Только OCR, без LLM (source_lines.txt)")
    probe_cmd.add_argument("input", type=Path, help="PDF для OCR-probe")

    verify_cmd = sub.add_parser("verify", help="Post-verification по logs/run_* и output xlsx")
    verify_cmd.add_argument(
        "run_dir",
        type=Path,
        help="Каталог прогона (logs/run_<имя>)",
    )
    verify_cmd.add_argument(
        "-x",
        "--xlsx",
        type=Path,
        default=None,
        help="Путь к xlsx (по умолчанию ищется в output/)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "parse":
        pipeline = StatementLlmPipeline()
        result = pipeline.parse_pdf(args.input, args.output)
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0
    if args.command == "probe":
        from app.config import load_pipeline_config, resolve_input_path
        from app.pdf_source import extract_pdf_lines
        from app.run_logs import RunLogs

        input_path = resolve_input_path(args.input)
        if not input_path.exists():
            raise FileNotFoundError(str(input_path))
        pipe_cfg = load_pipeline_config()
        from app.service_contract import write_service_contract

        logs = RunLogs(run_name=f"probe_{input_path.stem}")
        write_service_contract(logs)
        extraction = extract_pdf_lines(
            input_path,
            ocr_lang=pipe_cfg.ocr_lang,
            ocr_dpi=pipe_cfg.ocr_dpi,
        )
        logs.write_source("source_lines.txt", "\n".join(extraction.lines))
        logs.write_text(
            "extraction_meta.txt",
            (
                f"mode={extraction.mode}\n"
                f"pages={extraction.pages}\n"
                f"ocr_rotation_degrees={extraction.ocr_rotation_degrees}\n"
                f"ocr_layout={extraction.ocr_layout}\n"
            ),
        )
        print(
            json.dumps(
                {
                    "input_path": str(input_path),
                    "logs_dir": str(logs.path),
                    "lines": len(extraction.lines),
                    "mode": extraction.mode,
                    "ocr_layout": extraction.ocr_layout,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    if args.command == "verify":
        from app.verification.excel_loader import load_operations_from_excel
        from app.verification.post_run_verify import (
            run_post_verification,
            write_verification_report,
        )

        run_dir = args.run_dir
        if not run_dir.is_dir():
            raise FileNotFoundError(str(run_dir))
        source_lines = (run_dir / "source_lines.txt").read_text(encoding="utf-8").splitlines()
        strategy = (run_dir / "parse_strategy.txt").read_text(encoding="utf-8").strip()
        xlsx_path = args.xlsx
        if xlsx_path is None:
            stem = run_dir.name.removeprefix("run_")
            candidate = OUTPUT_DIR / f"{stem}.xlsx"
            if candidate.is_file():
                xlsx_path = candidate
            else:
                matches = list(OUTPUT_DIR.glob(f"{stem}*.xlsx"))
                xlsx_path = matches[0] if matches else None
        operations = load_operations_from_excel(xlsx_path) if xlsx_path and xlsx_path.is_file() else []
        from app.formats.tbank_movement_ocr import detect_tbank_movement_reference, extract_tbank_header
        from app.formats.tbank_settlement_ocr import (
            detect_tbank_settlement_statement,
            extract_settlement_header,
        )
        from app.models import StatementHeader

        if detect_tbank_settlement_statement(source_lines):
            header = extract_settlement_header(source_lines)
        elif detect_tbank_movement_reference(source_lines):
            header = extract_tbank_header(source_lines)
        else:
            header = StatementHeader()

        report = run_post_verification(
            source_lines,
            strategy,
            operations,
            header,
            run_dir.name.removeprefix("run_"),
        )
        write_verification_report(run_dir, report)
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        return 1 if report.status == "FAIL" else 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
