from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from app.core.config import LOGS_DIR


class RunLogs:
    def __init__(self, run_name: str | None = None) -> None:
        stamp = run_name or datetime.now().strftime("run_%Y%m%d_%H%M%S")
        self.root = LOGS_DIR / stamp
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / "index.json"
        self.entries: list[dict[str, object]] = []
        self.write_text("source_meta.txt", f"started_at={datetime.now().isoformat()}\n")

    @property
    def path(self) -> str:
        return str(self.root)

    def write_source(self, name: str, content: str) -> None:
        self.write_text(name, content)

    def write_text(self, name: str, content: str) -> None:
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def write_prompt(self, scope: str, batch_index: int, attempt: int, system: str, user: str) -> None:
        folder = self.batch_dir(scope, batch_index) / f"attempt_{attempt:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "system.txt").write_text(system, encoding="utf-8")
        (folder / "user.txt").write_text(user, encoding="utf-8")

    def write_response(self, scope: str, batch_index: int, attempt: int, content: str) -> None:
        folder = self.batch_dir(scope, batch_index) / f"attempt_{attempt:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "response.txt").write_text(content, encoding="utf-8")

    def write_error(self, scope: str, batch_index: int, attempt: int, error: str) -> None:
        folder = self.batch_dir(scope, batch_index) / f"attempt_{attempt:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "error.txt").write_text(error, encoding="utf-8")
        self.append_index(scope, batch_index, attempt, ok=False, error=error)

    def write_success(self, scope: str, batch_index: int, attempt: int) -> None:
        self.append_index(scope, batch_index, attempt, ok=True, error="")

    def write_recovery(self, batch_index: int, operations_count: int) -> None:
        payload = {"batch_index": batch_index, "operations_count": operations_count}
        path = self.root / "recovery.jsonl"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def batch_dir(self, scope: str, batch_index: int) -> Path:
        return self.root / scope / f"batch_{batch_index:04d}"

    def append_index(
        self,
        scope: str,
        batch_index: int,
        attempt: int,
        ok: bool,
        error: str,
    ) -> None:
        self.entries.append(
            {
                "scope": scope,
                "batch_index": batch_index,
                "attempt": attempt,
                "ok": ok,
                "error": error,
            }
        )
        self.index_path.write_text(
            json.dumps(self.entries, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
