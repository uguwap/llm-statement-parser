from app.parsing.router import ParseRoute, resolve_parse_route


def test_cascade_mode() -> None:
    assert resolve_parse_route([], "cascade") is ParseRoute.CASCADE


def test_generic_only_route() -> None:
    lines = ["Строка 1: 1 17.04.2023 429794 044525974 20208810100000003320 01 0,00 20 000,00 test"]
    assert resolve_parse_route(lines, "generic_only") is ParseRoute.GENERIC


def test_auto_unknown_uses_cascade() -> None:
    lines = ["Выписка по счёту", "Строка 1: произвольный текст без шаблона Т-Банка"]
    assert resolve_parse_route(lines, "auto") is ParseRoute.CASCADE


def test_structured_only_unknown_uses_cascade() -> None:
    assert resolve_parse_route(["foo"], "structured_only") is ParseRoute.CASCADE


def test_auto_detects_settlement() -> None:
    row = "1 17.04.2023 429794 044525974 20208810100000003320 01 0,00 20 000,00 x"
    lines = [
        "Bbinucka no pacueTHomy cueTy",
        row,
        row.replace("17.04", "18.04").replace("429794", "425779"),
        row.replace("17.04", "19.04").replace("429794", "902173"),
    ]
    assert resolve_parse_route(lines, "auto") is ParseRoute.SETTLEMENT
