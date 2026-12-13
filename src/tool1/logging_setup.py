import logging
import os
from logging.handlers import TimedRotatingFileHandler

from src.tool2.logging_setup import format_exception_detail  # noqa: F401  (re-exported)

LOG_DIR = os.environ.get("TOOL1_LOG_DIR", "log")
LOG_FILE = os.path.join(LOG_DIR, "tool1.log")
ROTATE_EVERY_DAYS = 3
BACKUP_COUNT = 10  # rotated files kept (~30 days)

logger = logging.getLogger("tool1")
logger.setLevel(logging.INFO)
if not logger.handlers:
    _formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    _console_handler = logging.StreamHandler()
    _console_handler.setFormatter(_formatter)
    logger.addHandler(_console_handler)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        _file_handler = TimedRotatingFileHandler(
            LOG_FILE,
            when="D",
            interval=ROTATE_EVERY_DAYS,
            backupCount=BACKUP_COUNT,
            encoding="utf-8",
        )
        _file_handler.setFormatter(_formatter)
        logger.addHandler(_file_handler)
    except OSError:
        logger.warning(f"could not open log file {LOG_FILE!r}, file logging disabled")
