import logging

import pytest
import structlog

from santa.core.logs import configure_logging


def test_configure_logging_uses_requested_level(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("ERROR")
    try:
        assert logging.getLogger().level == logging.ERROR
        logger = structlog.get_logger("santa.test.logs.level")
        logger.warning("скрытое предупреждение")
        logger.error("видимая ошибка")
        output = capsys.readouterr().out
        assert "скрытое предупреждение" not in output
        assert "видимая ошибка" in output
    finally:
        configure_logging("WARNING")
