# Generic cascade — «луковица» для неизвестных выписок

## Чем это НЕ является

**`pdf-statement-parser` generic flow** — это не каскад LLM:

| pdf-statement-parser | local-llm-statement-parser |
|--------------------|----------------------------|
| Camelot / pdfplumber → **таблица** | OCR / text layer → **строки** |
| Regex mapping колонок | Промпты + JSON |
| pdfplumber verify сумм | `post_run_verify` + эталоны |
| Скан без text layer → **422** | Наш основной кейс |

Идею «общий слой для всех банков» из prod переносим **по смыслу** (fallback + нормализация + verify), но **механика** — LLM-каскад, потому что вход — OCR-текст, а не DataFrame Camelot.

## Цель

Один входной контракт для **любой** неопознанной выписки:

```
PDF → Extract → Cascade (N шагов LLM) → Excel → Verify → (repair loop)
```

Плагины `app/formats/*` остаются **fast path** (точные суммы). Cascade — **universal path**.

## Каскад шагов (v1)

```mermaid
flowchart TD
    EX[0 Extract source_lines] --> S1[1 Classify layout]
    S1 --> S2[2 Header JSON]
    S2 --> S3[3 Operations batches]
    S3 --> S4[4 Normalize text]
    S4 --> S5[5 post_run_verify]
    S5 -->|PASS| OUT[Excel]
    S5 -->|WARN/FAIL| S6[6 Critic repair]
    S6 --> S4
    S4 --> S5
```

| Шаг | Промпт | Вход | Выход | Меняет суммы? |
|-----|--------|------|-------|----------------|
| 1 Classify | `CLASSIFY_SYSTEM` | Сэмпл OCR + метаданные | `layout_family`, `amount_pattern`, `risks` | Нет |
| 2 Header | `HEADER_SYSTEM` | `source_header` | `StatementHeader` | Нет |
| 3 Operations | `OPERATIONS_SYSTEM` + hint из шага 1 | Батчи `source_operations` | `list[StatementOperation]` | **Да** (извлечение) |
| 4 Normalize | `GENERIC_PURPOSE_SYSTEM` | Операции с `ocr_purpose` | Только `payment_purpose` | Нет |
| 5 Verify | код | operations + source | PASS/WARN/FAIL | Нет |
| 6 Critic | `CRITIC_REPAIR_SYSTEM` | Проблемные index + OCR | Патч полей | Только по флагу (v1: purpose) |

Шаг 1 выбирает **подсказку** для шага 3 (movement-like / settlement-like / freeform), а не отдельный код парсера — так достигается «промпт под выписку» без N модулей.

## Repair loop («луковица», уровень C)

Единый модуль `app/verification/repair_loop.py` — для **всех** путей (плагин, cascade, legacy):

1. `post_run_verify` → `issues`.
2. Если `VERIFY_REPAIR=1` и issue ремонтопригоден — `critic_repair` + опционально normalize purpose.
3. До `CASCADE_MAX_REPAIR_ROUNDS` раундов (имя env историческое, действует на весь pipeline).
4. Excel пишется после repair; финальный `verification_report` в `logs/run_*`.

## Режимы `PARSE_MODE`

| Режим | Поведение |
|-------|-----------|
| `auto` | Плагин layout → иначе **generic cascade** |
| `cascade` | Всегда generic cascade (игнор плагинов) |
| `generic_only` | Один проход OPERATIONS (legacy, без classify) |
| `structured_only` | Плагины → иначе cascade |

Для прод-пилота неизвестных банков: **`PARSE_MODE=cascade`**.

## Roadmap (v2+)

- Автогенерация промпта шага 3 из JSON classify (отдельный файл в `logs/run_*/cascade_prompt.txt`).
- Векторный fingerprint таблицы → выбор few-shot примеров из `samples/`.
- Сверка totals с LLM-extract «итогов из шапки» (аналог reference checker).
- Объединение с dedicated: cascade только для `layout_family=unknown`.

## Код

- `app/generic_cascade/` — runner и промпты
- `app/parsing/router.py` — `ParseRoute.CASCADE`
- `app/services/statement_pipeline.py` — ветка cascade
