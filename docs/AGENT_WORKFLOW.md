# Workflow для ИИ-агента: local-llm-statement-parser

Локальный сервис: **скан/PDF без текстового слоя → Excel** (legacy-формат под `excel-statement-parser`).

Не заменяет `pdf-statement-parser` (Camelot + pdfplumber verify). Используется, когда основной PDF-пайплайн не применим.

**Принципы (обязательно к прочтению):** [SERVICE_PRINCIPLES.md](SERVICE_PRINCIPLES.md) — приоритет операций, сверка, универсальность без хардкода. В каждом прогоне дублируется в `logs/.../service_contract.txt`.

---

## Структура каталогов

| Путь | Назначение | В git |
|------|------------|-------|
| `inbox/` | Новые PDF на обработку (положить файл → запустить CLI) | только `.gitkeep` |
| `samples/` | Эталонные/референсные PDF для регрессии (например `Тинькофф_.pdf`) | по согласованию |
| `output/` | Готовые `.xlsx` | игнор |
| `logs/run_<имя>/` | Артефакты прогона: OCR, LLM, стратегия | игнор |
| `app/` | Код пайплайна | да |
| `app/formats/` | Структурные парсеры по layout (не по одному файлу) | да |
| `docs/` | Документация для людей и агентов | да |
| `scripts/` | Вспомогательные CLI (сверка эталона и т.п.) | да |
| `tests/` | pytest, без реального LLM в unit-тестах | да |

Корень модуля: `local-llm-statement-parser/` (не путать с `pdf-statement-parser/`).

---

## Поток обработки (end-to-end)

```mermaid
flowchart TD
    A[PDF в inbox/ или путь] --> B{Текстовый слой?}
    B -->|да, >= 80 символов| C[extract_text_layer_lines]
    B -->|нет| D[OCR pymupdf + Tesseract]
    D --> E[OSD поворот стр.1]
    E --> F{row_cluster vs plain}
    F --> G[Нумерация Строка N: стр.P ...]
    C --> G
    G --> H{detect_tbank_movement_reference?}
    H -->|да| I[group_tbank_operation_blocks]
    I --> J{TBANK_LLM_NORMALIZE=1?}
    J -->|да| K[LLM normalize блоков]
    K --> L[reconcile debit/credit с OCR]
    J -->|нет| M[parse_tbank_operations_from_lines]
    H -->|нет| N[LLM батчи операций + recovery]
    L --> O[Excel output/]
    M --> O
    N --> O
```

### Фазы

1. **Извлечение текста** — `app/pdf_source.py`
2. **Детект формата** — `app/formats/tbank_movement_ocr.py` (`detect_tbank_movement_reference`)
3. **Структурный разбор** — regex + склейка многострочных назначений
4. **LLM (опционально)** — только нормализация русского текста и канонической строки; суммы не выдумывать
5. **Сборка Excel** — `app/excel_builder.py`

Стратегии в `logs/.../parse_strategy.txt`:

| Значение | Когда |
|----------|--------|
| `tbank_movement_ocr+llm_normalize` | Т-Банк ДДС, по умолчанию |
| `tbank_movement_ocr` | Т-Банк без LLM (`TBANK_LLM_NORMALIZE=0`) |
| `tbank_settlement_ocr+llm_purpose` | Выписка по р/с: regex-строки + LLM только назначения |
| `tbank_settlement_ocr` | Выписка по р/с без LLM (`SETTLEMENT_LLM_NORMALIZE=0`) |
| `llm_batches` | Неизвестный layout |

---

## Чеклист перед правками кода

1. **Открыть PDF глазами** (2–3 страницы): банк, тип («справка о движении ДС»), ориентация, колонки.
2. **OCR-probe без LLM** (дешёво):
   ```powershell
   python -m app.cli probe "имя.pdf"
   ```
   Читать `logs/probe_<имя>/source_lines.txt` и `extraction_meta.txt` (`ocr_rotation_degrees`, `ocr_layout`).
3. **Сопоставить с форматом** — `docs/formats/TBANK_MOVEMENT.md` или добавить новый файл в `docs/formats/`.
4. **Сверить 5–15 операций** с PDF вручную (даты, знак, сумма, хвост назначения).
5. **Править по классу layout**, не под один файл. Добавить тест в `tests/`.
6. **Полный прогон**:
   ```powershell
   python -m app.cli parse "имя.pdf" -o "output/имя.xlsx"
   ```

Агент **не должен** гонять полный LLM на нечитаемом OCR без шагов 1–3.

### Сверка (кратко)

| Шаг | Артефакт | Вопрос |
|-----|----------|--------|
| Probe | `source_lines.txt` | Есть ли дата+сумма в сырье? |
| Parse | `output/*.xlsx` | Совпадают ли контрольные операции с PDF? |
| Регрессия | `pytest`, `scripts/compare_etalon_block.py` | Не сломали класс layout? |
| Метрика | `total_operations` | Порядок величины совпадает с PDF, без «тихих» дыр |

Подробно: раздел «Как сверяем» в [SERVICE_PRINCIPLES.md](SERVICE_PRINCIPLES.md).

### Post-verification (автоматически после `parse`)

В `logs/run_*/`:

| Файл | Содержание |
|------|------------|
| `verification_report.txt` | PASS / WARN / FAIL, покрытие OCR→операции, эталоны |
| `verification_report.json` | то же для скриптов |

Повторная проверка без OCR:

```powershell
python -m app.cli verify "logs/run_Тинькофф_" -x "output/Тинькофф_-v6.xlsx"
```

Эталоны: `samples/etalons/*.json` (regex `match` по имени PDF).

---

## Контракт сумм (Т-Банк и аналоги)

| Знак в выписке | Поля Excel |
|----------------|------------|
| `-` / расход без `+` | `debit_amount` = сумма, `credit_amount` = 0 |
| `+` / «Пополнение» | `credit_amount` = сумма, `debit_amount` = 0 |

После LLM — `reconcile_operation_with_ocr_block`: приоритет у regex-парсера сырого блока.

**Запрещено:** подставлять суммы, которых нет в OCR (даже если «очевидно» из соседних строк).

---

## Новый банк / новый layout

1. Зафиксировать признаки детекта (маркеры в шапке, паттерн строки операции).
2. Создать `app/formats/<bank>_<layout>.py` + `docs/formats/<BANK>.md`.
3. Подключить детект в `app/pipeline.py` (ветка до generic LLM).
4. Эталонный PDF в `samples/`, тест на класс аномалии в `tests/`.
5. Обновить индекс `docs/FORMATS.md`.

---

## Переменные окружения

См. `.env.example`. Минимум: `LLM_API_KEY`, Tesseract в `PATH`, пакет `rus`.

Ключевые флаги:

- `TBANK_LLM_NORMALIZE=0` — быстрая проверка только OCR+regex
- `OCR_DPI=200` — баланс скорость/качество

---

## Связанные задачи репозитория

`tasks/Активные задачи/01-06 Local LLM statement parser — сканы в Excel.md`
