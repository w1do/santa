import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
BAD_DATABASE_URL = "postgresql+asyncpg://santa:santa@127.0.0.1:5999/unavailable"


def run_with_unavailable_database(
    arguments: list[str],
    environment_overrides: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("SANTA_")}
    environment["SANTA_DATABASE_URL"] = BAD_DATABASE_URL
    environment["SANTA_MCP_TOKEN"] = "test-token-0123456789"
    environment["SANTA_ENV"] = "dev"
    if environment_overrides is not None:
        environment.update(environment_overrides)
    return subprocess.run(
        [sys.executable, *arguments],
        cwd=BACKEND_DIR,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_migrate_fails_with_clear_message_when_database_unavailable() -> None:
    result = run_with_unavailable_database(["-m", "alembic", "-c", "alembic.ini", "upgrade", "head"])
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "Не удалось подключиться к базе данных" in output
    assert "SANTA_DATABASE_URL" in output
    assert "Traceback" not in output


def test_seed_fails_with_clear_message_when_database_unavailable() -> None:
    result = run_with_unavailable_database(
        ["-m", "santa.seed"],
        {"SANTA_DEMO_ADMIN_CONTACT": "demo-admin@example.com"},
    )
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "Не удалось подключиться к базе данных" in output
    assert "SANTA_DATABASE_URL" in output
    assert "Traceback" not in output


def test_seed_refuses_missing_admin_contact() -> None:
    result = run_with_unavailable_database(["-m", "santa.seed"])
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "явный контакт администратора" in output
    assert "Traceback" not in output


def test_seed_refuses_prod_environment() -> None:
    result = run_with_unavailable_database(["-m", "santa.seed"], {"SANTA_ENV": "prod"})
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "SANTA_ENV=dev" in output
    assert "Traceback" not in output
