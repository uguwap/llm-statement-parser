from pathlib import Path

from app.run_logs import RunLogs
from app.service_contract import SERVICE_CONTRACT_VERSION, write_service_contract


def test_service_contract_written_to_logs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    logs = RunLogs(run_name="test_contract")
    write_service_contract(logs)
    contract_path = Path(logs.path) / "service_contract.txt"
    assert contract_path.is_file()
    text = contract_path.read_text(encoding="utf-8")
    assert SERVICE_CONTRACT_VERSION in text
    assert "ANTI-PATTERNS" in text
    assert "one block = one operation" in text
