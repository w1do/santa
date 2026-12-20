SHELL := /bin/bash
.DEFAULT_GOAL := help
DEMO_ADMIN_CONTACT ?= demo-admin@santa.example

.PHONY: help env env-perms up down logs test lint seed demo smoke smoke-prod backup backup-verify backup-list

BACKUP ?=

help:
	@echo "make env    — создать .env из .env.example со случайными секретами и паролем БД"
	@echo "make env-perms — выставить .env права 600 и проверить их"
	@echo "make up     — собрать и поднять стек, дождаться /ready"
	@echo "make down   — остановить стек"
	@echo "make logs   — логи всех сервисов"
	@echo "make smoke  — чистый запуск: down -v, make up, проверка /ready, сид-данных и frontend"
	@echo "make smoke-prod — проверка закрытой документации и заголовков прод-стека через прокси (SMOKE_PROD_URL)"
	@echo "make test   — postgres + pytest бэкенда на santa_test"
	@echo "make lint   — ruff, mypy и проверки frontend"
	@echo "make seed   — идемпотентный сид-демо"
	@echo "make demo   — сценарий прогона бэкенда"
	@echo "make backup  — создать зашифрованную резервную копию БД в prod-стеке"
	@echo "make backup-verify — проверить копию (BACKUP=имя, по умолчанию последняя)"
	@echo "make backup-list — показать резервные копии"

env:
	@umask 077; \
	if [ ! -f .env ]; then cp .env.example .env; fi; \
	ensure_secret() { \
		key="$$1"; min="$$2"; \
		value="$$(grep -E "^$$key=" .env | tail -n1 | cut -d= -f2-)"; \
		need=0; \
		if [ "$${#value}" -lt "$$min" ]; then need=1; fi; \
		case "$$value" in *change-me*|*CHANGE_ME*) need=1;; esac; \
		if [ "$$need" = "1" ]; then \
			secret="$$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"; \
			if grep -q "^$$key=" .env; then \
				sed -i "s|^$$key=.*|$$key=$$secret|" .env; \
			else \
				printf '%s=%s\n' "$$key" "$$secret" >> .env; \
			fi; \
		fi; \
	}; \
	ensure_secret SANTA_MCP_TOKEN 32; \
	ensure_secret SANTA_CMS_TOKEN_KEY 32; \
	ensure_secret SANTA_BACKUP_KEY 32; \
	password="$$(grep -E '^POSTGRES_PASSWORD=' .env | tail -n1 | cut -d= -f2-)"; \
	if [ -z "$$password" ]; then \
		password="$$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"; \
		sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$$password|" .env; \
		sed -i -E "s|^(SANTA_DATABASE_URL=[^:]+://[^:]+:)[^@]*@|\1$$password@|" .env; \
	fi; \
	chmod 600 .env

env-perms: env
	@bash scripts/check-env-perms.sh

up: env env-perms
	@set -a; . ./.env; set +a; set -e; \
	export SANTA_DEMO_ADMIN_CONTACT="$${SANTA_DEMO_ADMIN_CONTACT:-$(DEMO_ADMIN_CONTACT)}"; \
	export SANTA_ADMIN_CONTACTS="$${SANTA_ADMIN_CONTACTS:-$$SANTA_DEMO_ADMIN_CONTACT}"; \
	docker compose --profile dev up -d --build postgres; \
	docker compose --profile dev run --rm migrate; \
	docker compose --profile dev run --rm seed; \
	if [ ! -f frontend/Dockerfile ]; then \
		echo "frontend/Dockerfile не найден — поднимаю postgres, migrate, seed и backend"; \
		docker compose --profile dev up -d --build backend; \
	else \
		docker compose --profile dev up -d --build backend frontend; \
	fi; \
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
	@set -a; . ./.env; set +a; \
	test_url="$${SANTA_TEST_DATABASE_URL:-postgresql+asyncpg://$${POSTGRES_USER:-santa}:$${POSTGRES_PASSWORD}@localhost:$${SANTA_POSTGRES_PORT:-5440}/santa_test}"; \
	cd backend && SANTA_TEST_DATABASE_URL="$$test_url" uv run pytest -q && uv run python scripts/check_coverage.py

lint:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src
	@if [ -f frontend/package.json ]; then \
		pnpm --dir frontend lint && pnpm --dir frontend typecheck; \
	else \
		echo "frontend/package.json не найден — проверки frontend пропущены"; \
	fi

seed: env
	@set -a; . ./.env; set +a; set -e; \
	export SANTA_DEMO_ADMIN_CONTACT="$${SANTA_DEMO_ADMIN_CONTACT:-$(DEMO_ADMIN_CONTACT)}"; \
	export SANTA_ADMIN_CONTACTS="$${SANTA_ADMIN_CONTACTS:-$$SANTA_DEMO_ADMIN_CONTACT}"; \
	docker compose --profile dev run --rm seed

demo: env
	@set -a; . ./.env; set +a; \
	export SANTA_DEMO_ADMIN_CONTACT="$${SANTA_DEMO_ADMIN_CONTACT:-$(DEMO_ADMIN_CONTACT)}"; \
	cd backend && uv run python -m santa.demo

smoke: env
	bash scripts/smoke.sh

smoke-prod:
	SMOKE_PROD=1 bash scripts/smoke.sh

backup:
	docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup create

backup-verify:
	docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup verify $(BACKUP)

backup-list:
	docker compose -f docker-compose.prod.yml run --rm backup python -m santa.backup list
