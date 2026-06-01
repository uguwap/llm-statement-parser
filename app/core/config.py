from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

MODULE_ROOT = Path(__file__).resolve().parent.parent.parent
INBOX_DIR = MODULE_ROOT / "inbox"
OUTPUT_DIR = MODULE_ROOT / "output"
LOGS_DIR = MODULE_ROOT / "logs"
SAMPLES_DIR = MODULE_ROOT / "samples"
DOCS_DIR = MODULE_ROOT / "docs"


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    base_url: str
    model: str
    temperature: float
    max_concurrency: int
    request_timeout: int
    max_retries: int


@dataclass(frozen=True)
class PipelineConfig:
    batch_size: int
    checkpoint_interval: int
    ocr_lang: str
    ocr_dpi: int
    tbank_llm_normalize: bool
    tbank_llm_normalize_batch_size: int
    settlement_llm_normalize: bool
    settlement_llm_normalize_batch_size: int
    parse_mode: str
    cascade_max_repair_rounds: int
    verify_repair: bool


def ensure_dirs() -> None:
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)


def resolve_input_path(path: Path) -> Path:
    candidate = path.expanduser()
    if candidate.is_file():
        return candidate.resolve()
    inbox_candidate = INBOX_DIR / candidate.name
    if inbox_candidate.is_file():
        return inbox_candidate.resolve()
    samples_candidate = SAMPLES_DIR / candidate.name
    if samples_candidate.is_file():
        return samples_candidate.resolve()
    return candidate.resolve()


def load_env() -> None:
    env_local = MODULE_ROOT / ".env.local"
    if env_local.exists():
        load_dotenv(env_local, override=True, encoding="utf-8-sig")
    else:
        load_dotenv(MODULE_ROOT / ".env.example", override=False, encoding="utf-8-sig")


def load_llm_config() -> LLMConfig:
    load_env()
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("LLM_API_KEY must be set in local-llm-statement-parser/.env.local")
    return LLMConfig(
        api_key=api_key,
        base_url=os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").strip(),
        model=os.environ.get("LLM_MODEL", "deepseek-chat").strip(),
        temperature=float(os.environ.get("LLM_TEMPERATURE", "0.0")),
        max_concurrency=int(os.environ.get("LLM_MAX_CONCURRENCY", "5")),
        request_timeout=int(os.environ.get("LLM_REQUEST_TIMEOUT", "120")),
        max_retries=int(os.environ.get("LLM_MAX_RETRIES", "3")),
    )


def load_pipeline_config() -> PipelineConfig:
    load_env()
    return PipelineConfig(
        batch_size=int(os.environ.get("BATCH_SIZE", "12")),
        checkpoint_interval=int(os.environ.get("CHECKPOINT_INTERVAL", "10")),
        ocr_lang=os.environ.get("OCR_LANG", "rus+eng").strip(),
        ocr_dpi=int(os.environ.get("OCR_DPI", "200")),
        tbank_llm_normalize=os.environ.get("TBANK_LLM_NORMALIZE", "1").strip() not in ("0", "false", "no"),
        tbank_llm_normalize_batch_size=int(os.environ.get("TBANK_LLM_NORMALIZE_BATCH_SIZE", "6")),
        settlement_llm_normalize=os.environ.get("SETTLEMENT_LLM_NORMALIZE", "1").strip()
        not in ("0", "false", "no"),
        settlement_llm_normalize_batch_size=int(
            os.environ.get("SETTLEMENT_LLM_NORMALIZE_BATCH_SIZE", "8")
        ),
        parse_mode=os.environ.get("PARSE_MODE", "auto").strip().lower(),
        cascade_max_repair_rounds=int(os.environ.get("CASCADE_MAX_REPAIR_ROUNDS", "2")),
        verify_repair=os.environ.get("VERIFY_REPAIR", "1").strip() not in ("0", "false", "no"),
    )
