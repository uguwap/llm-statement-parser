# Слои приложения

```
app/
  cli.py                 # Точка входа CLI (parse | probe | verify)
  core/                  # Конфигурация и доменные модели
  infrastructure/        # Логи прогона, service contract
  extraction/            # PDF: text layer / OCR
  parsing/               # Маршрутизация layout, батчи, recovery
  formats/               # Плагины layout (Т-Банк settlement, movement, …)
  llm/                   # OpenAI-совместимый клиент и промпты
  export/                # Excel legacy + нормализация полей
  services/              # Оркестратор пайплайна
  verification/          # post_run_verify + repair_loop (уровень C для всех путей)
  generic_cascade/       # classify → ops → purpose (уровень B)
```

| Слой | Ответственность |
|------|-----------------|
| `core` | Env, пути, `StatementHeader` / `StatementOperation` |
| `extraction` | Только извлечь текст из PDF |
| `parsing.router` | Выбор: settlement / movement / generic LLM |
| `formats/*` | Быстрый точный разбор известного layout |
| `llm` | Промпты; не подменяет суммы на settlement |
| `export` | Единый контракт Excel для downstream |
| `verification` | Автоматическая приёмка прогона |
| `services` | Склейка слоёв в `parse_pdf` |

Старые импорты `app.config`, `app.pipeline` — тонкие re-export для совместимости.
