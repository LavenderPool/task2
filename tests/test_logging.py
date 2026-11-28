import logging
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.logging_config import UVICORN_LOGGERS, setup_logging
from app.main import app

ALL_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


@pytest.fixture
def restore_logging() -> Generator[None, None, None]:
    """setup_logging меняет глобальное состояние logging; откатываем его после теста."""
    names = ["", *UVICORN_LOGGERS]
    saved = {}
    for name in names:
        logger = logging.getLogger(name)
        saved[name] = (logger.level, logger.propagate, list(logger.handlers))
    yield
    for name, (level, propagate, handlers) in saved.items():
        logger = logging.getLogger(name)
        for handler in list(logger.handlers):
            if handler not in handlers:
                logger.removeHandler(handler)
        logger.setLevel(level)
        logger.propagate = propagate


def test_log_level_default_is_info(monkeypatch):
    monkeypatch.delenv("LOG_LEVEL", raising=False)

    assert Settings(_env_file=None).log_level == "INFO"


def test_log_level_is_read_from_env(monkeypatch, restore_logging):
    monkeypatch.setenv("LOG_LEVEL", "debug")

    level = Settings(_env_file=None).log_level
    setup_logging(level)

    assert level == "debug"
    assert logging.getLogger().level == logging.DEBUG


def test_invalid_log_level_falls_back_to_info(capsys, restore_logging):
    setup_logging("VERBOSE")

    assert logging.getLogger().level == logging.INFO
    out = capsys.readouterr().out
    assert "WARNING" in out
    assert "VERBOSE" in out


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        ("DEBUG", {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}),
        ("INFO", {"INFO", "WARNING", "ERROR", "CRITICAL"}),
        ("WARNING", {"WARNING", "ERROR", "CRITICAL"}),
        ("ERROR", {"ERROR", "CRITICAL"}),
        ("CRITICAL", {"CRITICAL"}),
    ],
)
def test_level_threshold_filters_records(level, expected, capsys, restore_logging):
    setup_logging(level)
    logger = logging.getLogger("app.test_levels")

    for name in ALL_LEVELS:
        logger.log(getattr(logging, name), f"message-{name}")

    out = capsys.readouterr().out
    for name in ALL_LEVELS:
        assert (f"message-{name}" in out) is (name in expected), name


def test_debug_level_shows_request_details(client: TestClient, capsys, restore_logging):
    setup_logging("DEBUG")

    client.get("/v1/tasks", params={"status": "open"})

    out = capsys.readouterr().out
    assert "DEBUG [app.main] Incoming GET /v1/tasks" in out
    assert "DEBUG [app.routers.tasks] Listing tasks" in out


def test_info_logs_request_summary_and_mutations(client: TestClient, caplog):
    caplog.set_level(logging.INFO)

    response = client.post("/v1/users", json={"email": "a@example.com", "display_name": "A"})

    assert response.status_code == 201
    messages = [record.getMessage() for record in caplog.records]
    assert any(m.startswith("Created user id=") for m in messages)
    assert any(m.startswith("POST /v1/users -> 201") for m in messages)


def test_not_found_logs_warning(client: TestClient, caplog):
    caplog.set_level(logging.WARNING)

    response = client.get("/v1/users/999")

    assert response.status_code == 404
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert any("User id=999 not found" in r.getMessage() for r in warnings)


def test_health_database_failure_logs_error(client: TestClient, monkeypatch, caplog):
    class BrokenEngine:
        def connect(self):
            raise RuntimeError("down")

    monkeypatch.setattr("app.main.engine", BrokenEngine())
    caplog.set_level(logging.ERROR)

    response = client.get("/health")

    assert response.status_code == 503
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert any("Health check failed" in r.getMessage() for r in errors)


def test_startup_without_database_logs_critical(monkeypatch, caplog):
    class BrokenEngine:
        def connect(self):
            raise RuntimeError("down")

    monkeypatch.setattr("app.main.engine", BrokenEngine())
    caplog.set_level(logging.CRITICAL)

    with TestClient(app):
        pass

    criticals = [r for r in caplog.records if r.levelno == logging.CRITICAL]
    assert any("Database is unreachable at startup" in r.getMessage() for r in criticals)
