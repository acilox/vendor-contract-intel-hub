# ============================================================
# Vendor & Contract Intelligence Hub — multi-stage image
# ============================================================

FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src/ ./src/

RUN pip install --upgrade pip && \
    pip install --prefix=/install .

# ============================================================
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/usr/local/bin:${PATH}"

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 vci \
    && useradd --uid 1000 --gid vci --shell /bin/bash --create-home vci

WORKDIR /app

COPY --from=builder /install /usr/local
COPY --chown=vci:vci src/ ./src/
COPY --chown=vci:vci policies/ ./policies/
COPY --chown=vci:vci doctype_schemas/ ./doctype_schemas/
COPY --chown=vci:vci data/ ./data/
COPY --chown=vci:vci alembic/ ./alembic/
COPY --chown=vci:vci alembic.ini ./alembic.ini

USER vci

EXPOSE 8000

ENTRYPOINT ["python", "-m", "vci_hub.cli.main"]
CMD ["serve"]
