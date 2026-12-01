
# ==========================================
# ETAPA 1: BUILDER
# ==========================================
FROM python:3.14-slim AS builder

WORKDIR /app

COPY pyproject.toml ./
COPY src ./src

RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir --prefix=/install .


# ==========================================
# ETAPA 2: PRODUCCIÓN
# ==========================================
FROM python:3.14-slim AS production

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

# Copiar dependencias instaladas
COPY --from=builder /install /usr/local

# Crear usuario sin privilegios
RUN groupadd --system appgroup && \
    useradd --system --gid appgroup --create-home appuser

COPY --chown=appuser:appgroup src ./src

COPY --chown=appuser:appgroup alembic ./alembic
COPY --chown=appuser:appgroup alembic.ini ./

USER appuser

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
