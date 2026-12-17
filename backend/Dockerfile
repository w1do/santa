FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder
ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PATH="/app/.venv/bin:$PATH"
WORKDIR /app
RUN useradd --create-home --uid 10001 santa
COPY --from=builder /app/.venv /app/.venv
COPY --chown=santa:santa alembic.ini ./
COPY --chown=santa:santa alembic ./alembic
USER santa
EXPOSE 8000
CMD ["uvicorn", "santa.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
