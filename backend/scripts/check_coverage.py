import subprocess
import sys
import tomllib
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    config = tomllib.loads((BACKEND_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    thresholds: dict[str, int] = config["tool"]["santa"]["coverage"]
    failed = False
    for module, minimum in thresholds.items():
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "coverage",
                "report",
                f"--include=*/modules/{module}/*",
                f"--fail-under={minimum}",
                "--show-missing",
            ],
            cwd=BACKEND_ROOT,
            check=False,
        )
        if result.returncode != 0:
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
