from app.formats.pdf_page_filter import find_statement_page_range
from app.formats.tbank_settlement_ocr import (
    extract_settlement_header,
    line_looks_like_settlement_row,
    parse_settlement_operations_from_lines,
    parse_settlement_row,
)


def test_line_looks_like_settlement_row() -> None:
    line = "1 17.04.2023 429794 044525974 20208810100000003320 01 0,00 20 000,00 KYXAPEHKO"
    assert line_looks_like_settlement_row(line)


def test_period_line_is_not_transaction() -> None:
    line = "3a nepuvog c 15.04.2023 no 19.08.2025"
    assert not line_looks_like_settlement_row(line)
    assert parse_settlement_row(line) is None


def test_balance_line_is_not_transaction() -> None:
    line = "O6opoTi 3a feHb 0,00 128 000,00"
    assert not line_looks_like_settlement_row(line)


def test_parse_settlement_row_debit_credit() -> None:
    line = "44 29.05.2023 833976 044030707 40817810217066043428 01 0,00 719 000,00 Opis"
    op = parse_settlement_row(line)
    assert op is not None
    assert op.debit_amount == "0.00"
    assert op.credit_amount == "719000.00"


def test_multiline_purpose_stitch() -> None:
    lines = [
        "Строка 1: 4 19.04.2023 902173 044525974 20208810500000003205 01 0,00 20 000,00 HeMCTION3OBaHHEIX",
        "Строка 2: nogoTyeTHbix cpegcTB. HOC",
        "Строка 3: He o6naraetca.",
    ]
    ops = parse_settlement_operations_from_lines(lines)
    assert len(ops) == 1
    assert "HeMCTION" in ops[0].payment_purpose or "Неиспользован" in ops[0].payment_purpose
    assert "o6naraetca" in ops[0].payment_purpose or "облаг" in ops[0].payment_purpose


def test_header_ooo_and_inn_from_zone() -> None:
    lines = [
        "Строка 1: Bbinucka no pacueTHomy cueTy",
        "Строка 2: 000 \"ABPOPA\"",
        "Строка 3: PacueTHbI cuer: 40702810010001369244",
        "Строка 4: VHH: 7810975946",
    ]
    header = extract_settlement_header(lines)
    assert header.debtor_account_number == "40702810010001369244"
    assert header.debtor_inn == "7810975946"
    assert "ABPOPA" in header.debtor_name.upper()


def test_find_statement_page_range_skips_cover() -> None:
    page_texts = [
        "В ответ на Ваш запрос сообщает следующее",
        "Исх. № 123 от 08.10.2025",
        (
            "Выписка по расчетному счету\n"
            "По дебету По кредиту\n"
            "1 05.08.2020 7578671 044525974 01 100,00 0,00 test\n"
            "2 06.08.2020 3 044525974 01 200,00 0,00 test2"
        ),
    ]
    page_range = find_statement_page_range(page_texts, total_pages=3)
    assert page_range.start_page >= 1
    assert page_range.end_page == 3


def test_parse_from_numbered_lines() -> None:
    lines = [
        "Строка 1: [стр.2] 1 05.08.2020 7578671 044525974 70601810500002720230 17 1495,00 0,00 Popolnenie",
    ]
    ops = parse_settlement_operations_from_lines(lines)
    assert len(ops) == 1
    assert ops[0].debit_amount == "1495.00"
