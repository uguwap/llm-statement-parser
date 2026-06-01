from app.llm_settlement_normalize import apply_purpose_payload
from app.models import StatementOperation


def test_apply_purpose_payload_keeps_amounts() -> None:
    operations = [
        StatementOperation(
            document_operation_date="05.08.2020",
            debit_amount="0.00",
            credit_amount="150000.00",
            payment_purpose="Yn-13-1 of 29.07.2020",
        )
    ]
    payload = {
        "operations": [
            {
                "index": 1,
                "payment_purpose": "УПД-13-1 от 29.07.2020 за устройство",
            }
        ]
    }
    merged = apply_purpose_payload(operations, payload)
    assert merged[0].debit_amount == "0.00"
    assert merged[0].credit_amount == "150000.00"
    assert "УПД" in merged[0].payment_purpose
