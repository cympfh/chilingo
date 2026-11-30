# syntax=docker/dockerfile:1

# ---- フロントエンドをビルドする ----
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- API とビルド済みのフロントエンドを1つのコンテナで動かす ----
FROM python:3.13-slim AS runtime
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" \
    CHILINGO_DATA_DIR=/data \
    CHILINGO_STATIC_DIR=/app/static
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY chilingo ./chilingo
COPY --from=web /web/dist ./static
RUN useradd -m -u 1000 appuser && mkdir -p /data && chown appuser:appuser /data
USER appuser
VOLUME /data
EXPOSE 8094
CMD ["uvicorn", "--factory", "chilingo.app:create_app", "--host", "0.0.0.0", "--port", "8094", "--proxy-headers", "--forwarded-allow-ips=*"]
