# One image for the API, the worker, the scheduler and the migrations.
FROM python:3.13-slim-bookworm AS base

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

# Languages that OCR can read, as Debian package endings: "eng", or "eng ben" for Bengali too.
# Set OCR_LANGUAGES to match.
ARG TESSERACT_LANGUAGES="eng"
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-osd \
        $(for language in $TESSERACT_LANGUAGES; do echo "tesseract-ocr-$language"; done) \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home app && install -d -o app -g app /data/uploads /srv/backend
WORKDIR /srv/backend

COPY requirements.txt .
RUN pip install -r requirements.txt

FROM base AS development
COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt
COPY --chown=app:app . .
USER app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM base AS production
COPY alembic.ini .
COPY migrations migrations
COPY app app
USER app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
