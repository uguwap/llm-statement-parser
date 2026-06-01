# Индекс форматов выписок

Принципы сервиса: **[SERVICE_PRINCIPLES.md](SERVICE_PRINCIPLES.md)**.  
Workflow агента: **[AGENT_WORKFLOW.md](AGENT_WORKFLOW.md)**.

| Формат | Документация | Парсер | Эталон |
|--------|--------------|--------|--------|
| Т-Банк, справка о движении ДС | [formats/TBANK_MOVEMENT.md](formats/TBANK_MOVEMENT.md) | `app/formats/tbank_movement_ocr.py` | `samples/Тинькофф_.pdf` |
| Т-Банк, выписка по расчётному счёту | [formats/TBANK_SETTLEMENT.md](formats/TBANK_SETTLEMENT.md) | `tbank_settlement_ocr` + `llm_settlement_normalize` | `output/ООО_Аврора_т_банк.xlsx`, `output/Ответ_29-КП_Тбанк.xlsx` |
| Прочие (generic) | — | LLM `OPERATIONS_SYSTEM` | — |

Новый layout → новая строка в таблице + файл в `docs/formats/` + модуль в `app/formats/`.
