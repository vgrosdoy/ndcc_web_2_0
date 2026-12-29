import logging
import sys
import datetime
from logging.handlers import RotatingFileHandler

from .audit import current_actor
from .config import LOG_DIR, LOG_LEVEL

NOW = datetime.datetime.now()
TODAY = NOW.strftime("%Y-%m-%d")

_FORMAT = (
    "%(asctime)s -- %(filename)-15s -- %(lineno)-4d -- %(funcName)15s -- "
    "%(username)-10s -- %(levelname)-9s -- %(message)s"
)
_configured = False


class UsernameFilter(logging.Filter):
    """Ajoute le champ « username » à chaque enregistrement."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "username"):
            record.username = current_actor()
        return True


def _prepare(handler: logging.Handler) -> logging.Handler:
    handler.setFormatter(logging.Formatter(_FORMAT))
    handler.addFilter(UsernameFilter())
    return handler


def _file_handler(filename: str, max_mb: int, backups: int) -> RotatingFileHandler:
    return _prepare(
        RotatingFileHandler(
            LOG_DIR / filename, maxBytes=max_mb * 1024 * 1024, backupCount=backups, encoding="utf-8"
        )
    )


def setup_logging() -> None:
    global _configured
    if _configured:
        return
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    level = getattr(logging, LOG_LEVEL, logging.INFO)

    console = _prepare(logging.StreamHandler(sys.stderr))

    app_log = logging.getLogger("ndcc")
    app_log.setLevel(level)
    app_log.propagate = False
    app_log.addHandler(console)
    app_log.addHandler(_file_handler(f"ndcc.log_{TODAY}", 5, 5))

    audit_log = logging.getLogger("ndcc.audit")
    audit_log.setLevel(logging.INFO)
    audit_log.propagate = False
    audit_log.addHandler(console)
    audit_log.addHandler(_file_handler(f"audit.log_{TODAY}", 10, 20))

    _configured = True