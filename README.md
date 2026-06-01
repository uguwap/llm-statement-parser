# local-llm-statement-parser

Локальный сервис: **PDF/скан банковской выписки → Excel** (контракт `excel-statement-parser`).

Не заменяет `pdf-statement-parser` (Camelot + pdfplumber). Используется при **отсутствии текстового слоя** или для пилотной обработки сканов.

| Документ | Назначение |
|----------|------------|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Универсальный путь (LLM) vs плагины layout |
| [docs/SERVICE_PRINCIPLES.md](docs/SERVICE_PRINCIPLES.md) | Приоритеты, сверка, анти-хардкод |
| [docs/AGENT_WORKFLOW.md](docs/AGENT_WORKFLOW.md) | CLI, каталоги, чеклист |
| [app/LAYERS.md](app/LAYERS.md) | Структура кода по слоям |

## Структура репозитория

```
local-llm-statement-parser/
  app/
    cli.py              # parse | probe | verify
    core/               # config, models
    extraction/         # PDF → source_lines
    parsing/            # router, input_parser
    formats/            # плагины банков (Т-Банк …)
    llm/                # клиент API, промпты, normalize
    export/             # Excel
    services/           # оркестратор пайплайна
    verification/       # post-run QA
  inbox/                # входные PDF
  output/               # готовые xlsx
  logs/                 # артефакты прогона
  samples/              # эталоны
  Dockerfile
  docker-compose.yml
```

## Требования

- Python 3.12+
- [Tesseract](https://github.com/tesseract-ocr/tesseract) + `rus` / `eng`
- API-ключ LLM (OpenAI-совместимый, например DeepSeek)

## Настройка (локально)

```powershell
cd local-llm-statement-parser
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

copy .env.example .env.local
# Отредактировать .env.local: LLM_API_KEY=ваш_ключ

$env:PATH = "C:\Program Files\Tesseract-OCR;" + $env:PATH
```

## Docker

```powershell
cd local-llm-statement-parser
copy .env.example .env.local
# Заполнить LLM_API_KEY в .env.local

docker compose build
docker compose run --rm statement-parser probe "ООО_Аврора_т_банк.pdf"
docker compose run --rm statement-parser parse "Ответ_29-КП_Тбанк_08.10.2025.pdf" -o "output/Ответ_29-КП_Тбанк.xlsx"
```

PDF положить в `inbox/` или `samples/` (каталог примонтирован в контейнер).

Одноразовая сборка без compose:

```powershell
docker build -t local-llm-statement-parser .
docker run --rm --env-file .env.local -v "${PWD}/inbox:/app/inbox" -v "${PWD}/output:/app/output" -v "${PWD}/logs:/app/logs" local-llm-statement-parser parse "имя.pdf"
```

## CLI (без Docker)

```powershell
# OCR без LLM
python -m app.cli probe "имя.pdf"

# Полный прогон (extract → parse route → excel → verify)
python -m app.cli parse "имя.pdf" -o "output/имя.xlsx"

# Повторная верификация
python -m app.cli verify "logs/run_имя" -x "output/имя.xlsx"
```

## Режимы парсинга (`PARSE_MODE`)

| Режим | Описание |
|-------|----------|
| `auto` | Плагин layout если распознан, иначе **generic cascade** + verify/repair |
| `cascade` | **Каскад LLM** (classify → header → ops → normalize → verify → repair), см. [docs/GENERIC_CASCADE.md](docs/GENERIC_CASCADE.md) |
| `generic_only` | Один проход LLM по батчам (legacy) |
| `structured_only` | Только плагины; при неизвестном layout — предупреждение + fallback LLM |

## Финальные артефакты (settlement)

См. [output/README.md](output/README.md): `ООО_Аврора_т_банк.xlsx`, `Ответ_29-КП_Тбанк.xlsx`.

## Тесты

```powershell
python -m pytest tests/ -q
```

## Безопасность

- Секреты только в `.env.local` (в `.gitignore`).
- В репозитории — только `.env.example` с пустым `LLM_API_KEY`.
- ClickHouse и прочие креды **не относятся** к этому сервису.

## Задача в monorepo

`tasks/Активные задачи/01-06 Local LLM statement parser — сканы в Excel.md`
