from app.generic_cascade.runner import parse_classify_payload


def test_parse_classify_payload_defaults() -> None:
    result = parse_classify_payload(None)
    assert result.layout_family == "unknown"


def test_parse_classify_payload_full() -> None:
    payload = {
        "layout_family": "account_table",
        "amount_pattern": "debit_credit_columns",
        "operations_hint": "две колонки сумм",
        "header_present": True,
        "risks": ["multiline"],
    }
    result = parse_classify_payload(payload)
    assert result.layout_family == "account_table"
    assert result.risks == ["multiline"]
