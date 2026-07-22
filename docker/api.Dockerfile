FROM python:3.12.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

RUN addgroup --system evolens \
    && adduser --system --ingroup evolens --home /home/evolens evolens

WORKDIR /workspace

COPY pyproject.toml requirements.lock README.md LICENSE ./
COPY packages ./packages
COPY apps/__init__.py ./apps/__init__.py
COPY apps/api ./apps/api
COPY config ./config
COPY datasets ./datasets
COPY data/showcases ./data/showcases
COPY scripts ./scripts

RUN python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.13.0 \
    && python -m pip install --no-cache-dir -r requirements.lock \
    && python -m pip install --no-deps --no-build-isolation . \
    && mkdir -p /data \
    && chown evolens:evolens /data \
    && chmod +x /workspace/scripts/start-api-production.sh

ENV EVOLENS_DATA_DIR=/data

# Railway volume mounts replace the image-layer ownership at /data. The launcher starts
# as root only long enough to normalize that mount, then drops to this image's evolens
# account before migration or the API process begins.
USER root

EXPOSE 8000

HEALTHCHECK --interval=20s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT','8000') + '/health', timeout=3)" || exit 1

CMD ["/workspace/scripts/start-api-production.sh"]
