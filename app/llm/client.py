from __future__ import annotations

import json
import re
import time
from typing import Any

from openai import OpenAI

from app.core.config import LLMConfig
from app.llm.prompts import (
    HEADER_SYSTEM,
    OPERATIONS_SYSTEM,
    REPAIR_JSON_SYSTEM,
    SETTLEMENT_PURPOSE_SYSTEM,
    TBANK_NORMALIZE_SYSTEM,
)
from app.infrastructure.run_logs import RunLogs


def json_extract(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    body = text.strip()
    if body.startswith("```"):
        body = re.sub(r"^```(?:json)?\s*", "", body)
        body = re.sub(r"\s*```\s*$", "", body)
    start = body.find("{")
    end = body.rfind("}")
    if start < 0 or end <= start:
        return None
    chunk = body[start : end + 1]
    try:
        return json.loads(chunk)
    except json.JSONDecodeError:
        return None


class LlmClient:
    def __init__(self, cfg: LLMConfig, logs: RunLogs | None = None) -> None:
        self.cfg = cfg
        self.logs = logs
        self.client = OpenAI(
            api_key=cfg.api_key,
            base_url=cfg.base_url,
            timeout=cfg.request_timeout,
        )

    def extract_header(self, header_text: str) -> dict[str, Any] | None:
        return self.request_json(
            scope="header",
            batch_index=0,
            attempt_label="header",
            system_prompt=HEADER_SYSTEM,
            user_text=header_text,
        )

    def extract_operations(self, batch_text: str, batch_index: int) -> dict[str, Any] | None:
        return self.request_json(
            scope="operations",
            batch_index=batch_index,
            attempt_label=f"batch_{batch_index:04d}",
            system_prompt=OPERATIONS_SYSTEM,
            user_text=batch_text,
        )

    def normalize_tbank_blocks(self, batch_text: str, batch_index: int) -> dict[str, Any] | None:
        return self.request_json(
            scope="normalize",
            batch_index=batch_index,
            attempt_label=f"normalize_{batch_index:04d}",
            system_prompt=TBANK_NORMALIZE_SYSTEM,
            user_text=batch_text,
        )

    def normalize_settlement_purposes(
        self,
        batch_text: str,
        batch_index: int,
        purpose_system: str | None = None,
    ) -> dict[str, Any] | None:
        return self.request_json(
            scope="settlement_purpose",
            batch_index=batch_index,
            attempt_label=f"settlement_purpose_{batch_index:04d}",
            system_prompt=purpose_system or SETTLEMENT_PURPOSE_SYSTEM,
            user_text=batch_text,
        )

    def request_json(
        self,
        scope: str,
        batch_index: int,
        attempt_label: str,
        system_prompt: str,
        user_text: str,
    ) -> dict[str, Any] | None:
        last_error = ""
        for attempt in range(1, self.cfg.max_retries + 1):
            repair = attempt > 1
            system = REPAIR_JSON_SYSTEM if repair else system_prompt
            user = user_text if not repair else f"Ошибка парсинга: {last_error}\n\nИсходный текст:\n{user_text}"
            if self.logs:
                self.logs.write_prompt(scope, batch_index, attempt, system, user)
            try:
                response = self.client.chat.completions.create(
                    model=self.cfg.model,
                    temperature=self.cfg.temperature,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                )
                content = (response.choices[0].message.content or "").strip()
            except Exception as exc:
                last_error = str(exc)
                if self.logs:
                    self.logs.write_error(scope, batch_index, attempt, last_error)
                time.sleep(min(2 ** attempt, 8))
                continue
            if self.logs:
                self.logs.write_response(scope, batch_index, attempt, content)
            payload = json_extract(content)
            if payload is not None:
                if self.logs:
                    self.logs.write_success(scope, batch_index, attempt)
                return payload
            last_error = "invalid JSON"
            if self.logs:
                self.logs.write_error(scope, batch_index, attempt, last_error)
            time.sleep(min(2 ** attempt, 8))
        return None
