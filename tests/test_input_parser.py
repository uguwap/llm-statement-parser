from app.input_parser import build_batches, parse_numbered_lines, split_header_and_operations


def test_split_header_and_operations_detects_table() -> None:
    lines = [
        "Строка 1: Выписка по счету 40702810",
        "Строка 2: Клиент ООО Тест",
        "Строка 3: Дата Сумма Дебет Кредит",
        "Строка 4: 01.01.2024 1000.00 0.00 1000.00 Оплата",
    ]
    header, operations = split_header_and_operations(lines)
    assert len(header) >= 1
    assert len(operations) >= 1


def test_build_batches_chunks_lines() -> None:
    lines = [f"Строка {index}: line" for index in range(1, 8)]
    batches = build_batches(lines, batch_size=3)
    assert len(batches) == 3


def test_parse_numbered_lines_returns_batches() -> None:
    lines = [
        "Строка 1: Выписка по счету",
        "Строка 2: 01.01.2024 1000.00 0.00 оплата",
        "Строка 3: 02.01.2024 2000.00 0.00 перевод",
    ]
    parsed = parse_numbered_lines(lines, batch_size=2)
    assert parsed.batches
