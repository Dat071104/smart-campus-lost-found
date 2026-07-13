FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Tesseract OCR binary + English + Vietnamese language packs
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        tesseract-ocr-vie \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user and group (uid/gid 1001 for scoped access)
RUN addgroup --system --gid 1001 appgroup \
    && adduser --system --uid 1001 --ingroup appgroup --no-create-home appuser

COPY pyproject.toml README.md ./
COPY app ./app
COPY alembic.ini ./alembic.ini
COPY alembic ./alembic

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir . \
    && mkdir -p /app/uploads

# Ensure image-layer uploads dir is owned correctly (volume mounts still need entrypoint).
RUN chown -R appuser:appgroup /app/uploads /app

COPY scripts ./scripts
# Entrypoint fixes ownership of a fresh mounted uploads volume, then drops to appuser.
RUN chmod +x /app/scripts/docker-entrypoint.sh \
    && chown appuser:appgroup /app/scripts/docker-entrypoint.sh

EXPOSE 8000

# Start as root only long enough for entrypoint to chown the mounted volume and
# setpriv-drop to uid/gid 1001 (appuser). The app process never stays root.
ENTRYPOINT ["/app/scripts/docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
