from app.formats.tbank_movement_ocr import parse_tbank_operations_from_lines
from app.formats.tbank_ocr_rows import keep_ocr_token


def test_keep_ocr_token_preserves_zero_conf_amounts() -> None:
    assert keep_ocr_token("1500.00", 0) is True
    assert keep_ocr_token("000.00", 0) is True
    assert keep_ocr_token("19", 0) is True
    assert keep_ocr_token("+", 0) is True
    assert keep_ocr_token("noise", 0) is False


def test_parse_lines_with_spaced_thousands_amount() -> None:
    lines = [
        "Строка 1: 18.12.2017 19:35:02 - 19 000.00 RUB Onnata MAGAZIN GLAZOV",
        "Строка 2: 20.01.2018 17:33:13 + 1500.00 RUB Popolnenie Korona",
    ]
    ops = parse_tbank_operations_from_lines(lines)
    assert len(ops) == 2
    assert ops[0].debit_amount == "19000.00"
    assert ops[1].credit_amount == "1500.00"
