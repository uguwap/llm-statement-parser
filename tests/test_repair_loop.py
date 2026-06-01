from app.verification.repair_loop import issues_need_repair


def test_issues_need_repair_critical() -> None:
    assert issues_need_repair(["both_sides_positive=2"])
    assert issues_need_repair(["low_ocr_coverage"])
    assert issues_need_repair(["empty_purpose=3"])


def test_issues_need_repair_skips_header_only() -> None:
    assert not issues_need_repair(["debtor_inn missing"])


def test_issues_need_repair_no_operations() -> None:
    assert not issues_need_repair(["no_operations"])
