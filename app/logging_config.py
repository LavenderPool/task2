import logging
import logging.config

LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
VALID_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
DEFAULT_LEVEL = "INFO"
UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")

logger = logging.getLogger(__name__)


def setup_logging(level: str) -> None:
    """Настраивает логирование в stdout с уровнем из LOG_LEVEL.

    Некорректный уровень не останавливает приложение: используется INFO,
    а в лог пишется предупреждение.
    """
    requested = level.strip().upper()
    is_valid = requested in VALID_LEVELS
    effective = requested if is_valid else DEFAULT_LEVEL

    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {"default": {"format": LOG_FORMAT}},
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stdout",
                    "formatter": "default",
                },
            },
            "root": {"level": effective, "handlers": ["console"]},
            "loggers": {
                name: {"level": effective, "handlers": ["console"], "propagate": False}
                for name in UVICORN_LOGGERS
            },
        }
    )

    if not is_valid:
        logger.warning(
            "Invalid LOG_LEVEL=%r, falling back to %s (valid: %s)",
            level,
            DEFAULT_LEVEL,
            ", ".join(VALID_LEVELS),
        )
