from app.data_normalizer import normalize_amount, normalize_header, normalize_operation


def test_normalize_amount_handles_kopeck_dash() -> None:
    assert normalize_amount("250000-00") == "250000.00"


def test_normalize_operation_prefers_single_side_amount() -> None:
    op = normalize_operation(
        {
            "debit_amount": "100.00",
            "credit_amount": "50.00",
            "payment_purpose": "тест",
        }
    )
    assert op.debit_amount == "100.00"
    assert op.credit_amount == "0"


def test_normalize_header_currency_rub() -> None:
    header = normalize_header({"currency_code": "RUB"})
    assert header.currency_code == "643"
