SHELL := /bin/bash
.DEFAULT_GOAL := help

.PHONY: help up down logs test lint seed demo

help:
	@echo "make up     — собрать и поднять стек, дождаться /ready"
	@echo "make down   — остановить стек"
	@echo "make logs   — логи всех сервисов"
	@echo "make test   — postgres + pytest бэкенда на santa_test"
	@echo "make lint   — ruff, mypy и проверки frontend"
	@echo "make seed   — идемпотентный сид-демо"
	@echo "make demo   — сценарий прогона бэкенда"

up:
	@services=""; \
	if [ ! -f frontend/Dockerfile ]; then \
		echo "frontend/Dockerfile не найден — поднимаю postgres, migrate, seed и backend"; \
		services="postgres migrate seed backend"; \
	fi; \
	docker compose up -d --build $$services
	@for i in $$(seq 1 90); do \
		if curl -fsS http://localhost:$${SANTA_BACKEND_PORT:-8300}/ready >/dev/null 2>&1; then \
			echo "Backend: http://localhost:$${SANTA_BACKEND_PORT:-8300} (REST /api/v1, MCP /mcp, WS /api/v1/ws)"; \
			echo "Frontend: http://localhost:$${SANTA_FRONTEND_PORT:-3300}"; \
			exit 0; \
		fi; \
		sleep 2; \
	done; \
	docker compose ps; \
	echo "Backend не ответил на /ready за 180 секунд, смотри make logs"; \
	exit 1

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

test:
	docker compose up -d postgres
	@until docker compose exec -T postgres sh -c 'pg_isready -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"' >/dev/null 2>&1; do sleep 1; done
	@docker compose exec -T postgres sh -c 'psql -U "$$POSTGRES_USER" -d postgres -c "CREATE DATABASE santa_test"' 2>/dev/null || true
	cd backend && SANTA_TEST_DATABASE_URL=$${SANTA_TEST_DATABASE_URL:-postgresql+asyncpg://santa:santa@localhost:5440/santa_test} uv run pytest -q

lint:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src
	@if [ -f frontend/package.json ]; then \
		pnpm --dir frontend lint && pnpm --dir frontend typecheck; \
	else \
		echo "frontend/package.json не найден — проверки frontend пропущены"; \
	fi

seed:
	docker compose run --rm seed

demo:
	cd backend && uv run python -m santa.demo
