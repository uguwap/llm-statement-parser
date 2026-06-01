FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-rus \
        tesseract-ocr-eng \
        libgl1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY docs ./docs
COPY scripts ./scripts
COPY samples ./samples
COPY inbox/.gitkeep ./inbox/.gitkeep
COPY output/.gitkeep ./output/.gitkeep

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
ENV OCR_LANG=rus+eng
ENV OCR_DPI=200

ENTRYPOINT ["python", "-m", "app.cli"]
CMD ["--help"]
