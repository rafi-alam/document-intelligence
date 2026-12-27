# One image for the API, the worker, the scheduler and the migrations.

# The model for semantic search: all-MiniLM-L6-v2 (Apache 2.0), as packaged by the Chroma project.
# The checksum makes sure that it is always the same file.
FROM python:3.13-slim-bookworm AS search-model
ADD --checksum=sha256:913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3 \
    https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz /tmp/model.tar.gz
RUN mkdir /model \
    && tar -xzf /tmp/model.tar.gz -C /model --strip-components=1 --no-same-owner \
        onnx/model.onnx onnx/tokenizer.json \
    && chmod -R a+rX /model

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

COPY --from=search-model /model /opt/search-model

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
