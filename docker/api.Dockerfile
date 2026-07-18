FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /workspace

RUN addgroup --system evolens \
    && adduser --system --ingroup evolens --home /workspace evolens

COPY pyproject.toml README.md LICENSE ./
COPY packages ./packages
COPY apps/__init__.py ./apps/__init__.py
COPY apps/api ./apps/api
COPY config ./config
COPY datasets ./datasets
COPY scripts ./scripts

RUN python -m pip install . \
    && mkdir -p /workspace/.evolens /workspace/data/raw /workspace/data/processed \
       /workspace/data/cache /workspace/data/private /workspace/artifacts /workspace/exports \
    && chown -R evolens:evolens /workspace

USER evolens

EXPOSE 8000

HEALTHCHECK --interval=20s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["python", "-m", "uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
