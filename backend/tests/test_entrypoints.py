import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
BAD_DATABASE_URL = "postgresql+asyncpg://santa:santa@127.0.0.1:5999/unavailable"


def run_with_unavailable_database(arguments: list[str]) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["SANTA_DATABASE_URL"] = BAD_DATABASE_URL
    environment["SANTA_MCP_TOKEN"] = "test-token-0123456789"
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
    result = run_with_unavailable_database(["-m", "santa.seed"])
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "Не удалось подключиться к базе данных" in output
    assert "SANTA_DATABASE_URL" in output
    assert "Traceback" not in output
