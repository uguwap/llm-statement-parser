# Архитектура: универсальность и плагины

## Цель

Один сервис → **один Excel-контракт** для `excel-statement-parser`, независимо от банка и типа выписки.

## Три уровня обработки (как добиться «одного парсера»)

| Уровень | Механизм | Когда |
|---------|----------|--------|
| **A. Плагин layout** | `app/formats/*` + regex/склейка | Известный класс таблицы (Т-Банк р/с, Т-Банк ДДС) — **максимальная точность сумм** |
| **B. Generic cascade** | `generic_cascade/` (classify → header → ops → purpose) | Неизвестный layout / `PARSE_MODE=cascade` |
| **C. Verify + repair** | `verification/repair_loop` + `post_run_verify` | После A или B: critic + повтор verify (все пути) |

**«Один парсер без доработки» в индустрии** = уровень **B + C** (промпты + верификация).  
**Наш прод-подход** = **A при наличии плагина**, иначе B, всегда C.

Переключение: `PARSE_MODE` в `.env`:

| Значение | Поведение |
|----------|-----------|
| `auto` (default) | A если распознан layout → иначе B (cascade) |
| `cascade` | Всегда B, игнор плагинов |
| `generic_only` | Legacy single-shot LLM (без classify) |
| `structured_only` | A; иначе B (cascade) |

## Поток данных

```mermaid
flowchart TB
    PDF[PDF] --> EX[extraction]
    EX --> RT[parsing.router]
    RT -->|plugin| FMT[formats/*]
    RT -->|generic| LLM1[llm OPERATIONS]
    FMT --> LLM2[llm purpose optional]
    LLM1 --> EXL[export Excel]
    LLM2 --> EXL
    EXL --> VF[verification]
```

## Почему не только промпты

| Риск только LLM | Митигация |
|-----------------|-----------|
| Выдуманные суммы | Плагин A фиксирует дебет/кредит; на settlement LLM не трогает суммы |
| Пропуск строк | Батчи + recovery; verify coverage |
| Дорого на 150 стр. | Плагин A без извлечения «всей таблицы» в один prompt |

## Почему не только regex

| Риск только regex | Митигация |
|-------------------|-----------|
| Новый банк | Generic B |
| Ломанный OCR в назначении | LLM purpose (слой C) |

## Расширение без ломки контракта

1. Добавить `app/formats/<bank>_<layout>.py` + `detect_*`.
2. Зарегистрировать в `parsing/router.py`.
3. Эталон PDF + pytest + JSON в `samples/etalons/`.

Generic path **не удаляется** — это страховка для неизвестных файлов.

## Generic cascade (LLM «луковица»)

Для неизвестных выписок и OCR: **`PARSE_MODE=cascade`**.  
Подробно: [GENERIC_CASCADE.md](GENERIC_CASCADE.md).

Отличие от `pdf-statement-parser` generic: там таблица + regex; у нас — каскад промптов + `post_run_verify` + repair loop.

## Docker / деплой

См. корневой `README.md`: образ включает Tesseract (`rus+eng`), API-ключ монтируется через `.env.local` (не в git).
