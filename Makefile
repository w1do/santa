SHELL := /bin/bash
.DEFAULT_GOAL := help

.PHONY: help env up down logs test lint seed demo smoke

help:
	@echo "make env    — создать .env из .env.example со случайным SANTA_MCP_TOKEN"
	@echo "make up     — собрать и поднять стек, дождаться /ready"
	@echo "make down   — остановить стек"
	@echo "make logs   — логи всех сервисов"
	@echo "make smoke  — чистый запуск: down -v, make up, проверка /ready, сид-данных и frontend"
	@echo "make test   — postgres + pytest бэкенда на santa_test"
	@echo "make lint   — ruff, mypy и проверки frontend"
	@echo "make seed   — идемпотентный сид-демо"
	@echo "make demo   — сценарий прогона бэкенда"

env:
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		token=$$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))'); \
		sed "s|^SANTA_MCP_TOKEN=.*|SANTA_MCP_TOKEN=$$token|" .env > .env.tmp && mv .env.tmp .env; \
		echo "Создан .env из .env.example со случайным SANTA_MCP_TOKEN"; \
	fi

up: env
	@set -a; . ./.env; set +a; set -e; \
	services=""; \
	if [ ! -f frontend/Dockerfile ]; then \
		echo "frontend/Dockerfile не найден — поднимаю postgres, migrate, seed и backend"; \
		services="postgres migrate seed backend"; \
	fi; \
	docker compose up -d --build $$services; \
	backend_port="$${SANTA_BACKEND_PORT:-8300}"; \
	frontend_port="$${SANTA_FRONTEND_PORT:-3300}"; \
	for i in $$(seq 1 120); do \
		if curl -fsS "http://localhost:$$backend_port/ready" >/dev/null 2>&1; then \
			echo "Backend: http://localhost:$$backend_port (REST /api/v1, MCP /mcp, WS /api/v1/ws)"; \
			echo "Frontend: http://localhost:$$frontend_port"; \
			exit 0; \
		fi; \
		sleep 2; \
	done; \
	docker compose ps; \
	echo "Backend не ответил на /ready за 240 секунд, смотри make logs"; \
	exit 1

down: env
	docker compose down

logs: env
	docker compose logs -f --tail=100

test: env
	docker compose up -d postgres
	@until docker compose exec -T postgres sh -c 'pg_isready -U "$$POSTGRES_USER" -d "$$POSTGRES_DB"' >/dev/null 2>&1; do sleep 1; done
	@docker compose exec -T postgres sh -c 'psql -U "$$POSTGRES_USER" -d postgres -c "CREATE DATABASE santa_test"' 2>/dev/null || true
	@set -a; . ./.env; set +a; cd backend && SANTA_TEST_DATABASE_URL="$${SANTA_TEST_DATABASE_URL:-postgresql+asyncpg://santa:santa@localhost:5440/santa_test}" uv run pytest -q

lint:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src
	@if [ -f frontend/package.json ]; then \
		pnpm --dir frontend lint && pnpm --dir frontend typecheck; \
	else \
		echo "frontend/package.json не найден — проверки frontend пропущены"; \
	fi

seed: env
	docker compose run --rm seed

demo:
	cd backend && uv run python -m santa.demo

smoke: env
	bash scripts/smoke.sh
