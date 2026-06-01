from app.formats.tbank_movement_ocr import (
    group_tbank_operation_blocks,
    parse_tbank_operations_from_lines,
)


def test_parse_tbank_line_signs_debit_credit() -> None:
    lines = [
        "Строка 1: 27.10.2017 00:00:00 - 59.00 RUB Mnata 3a SMS",
        "Строка 2: 20.11.2017 19:47:10 +200.00 RUB Popolnenie Korona",
    ]
    ops = parse_tbank_operations_from_lines(lines)
    assert len(ops) == 2
    assert ops[0].debit_amount == "59.00"
    assert ops[0].credit_amount == "0"
    assert ops[1].credit_amount == "200.00"
    assert ops[1].debit_amount == "0"


def test_multiline_purpose_merged_by_date_block() -> None:
    lines = [
        "Строка 1: 06.05.2018 00:00:00 - 290.00 RUB Onnata v magazine",
        "Строка 2: prodolzhenie naznacheniya bez daty",
        "Строка 3: i esche odna stroka",
        "Строка 4: 07.05.2018 00:00:00 + 100.00 RUB Popolnenie",
    ]
    blocks = group_tbank_operation_blocks(lines)
    assert len(blocks) == 2
    ops = parse_tbank_operations_from_lines(lines)
    assert len(ops) == 2
    assert "prodolzhenie" in ops[0].payment_purpose
    assert "esche odna" in ops[0].payment_purpose


def test_optional_sign_defaults_to_debit_for_fee() -> None:
    lines = ["Строка 1: 27.09.2017 00:00:00 59.00 RUB Mnata SMS-GaHK"]
    ops = parse_tbank_operations_from_lines(lines)
    assert ops[0].debit_amount == "59.00"
    assert ops[0].credit_amount == "0"


def test_stitch_date_fragment_with_time_amount_line() -> None:
    lines = [
        "Строка 1: 22.10.2017 us",
        "Строка 2: 00:00:00 - 590.00 RUB Wrtpa@ 3a HeonnayeHHbIA",
    ]
    ops = parse_tbank_operations_from_lines(lines)
    assert len(ops) == 1
    assert ops[0].debit_amount == "590.00"
    assert ops[0].credit_amount == "0"
