import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from src.tool1.constants import MAX_WORKERS, POLL_INTERVAL_SECONDS, STATUS_PENDING
from src.tool1.logging_setup import format_exception_detail, logger
from src.tool1.pipeline import process_one_alta
from src.tool1.queries import fetch_pending_altas, uses_test_db


def main(debug: bool = False) -> None:
    """
    One batch: fetches every alta at STATUS_PENDING and processes them in a
    thread pool (the work is almost all I/O). The status change is the claim, so
    there is no checkpoint file: rows already moved on are never fetched again,
    and a restart simply picks up whatever is still pending.
    """
    altas = fetch_pending_altas(STATUS_PENDING)
    total = len(altas)
    logger.info(f"status {STATUS_PENDING}: found {total} alta(s) to process")
    if not altas:
        return

    counter = {"done": 0, "lock": threading.Lock()}
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        list(
            executor.map(
                lambda a: process_one_alta(a, total, counter, debug=debug), altas
            )
        )
    logger.info("batch complete")


def run(debug: bool = False) -> None:
    """
    Service entrypoint: runs main() on a loop. A failed batch is logged and
    retried next cycle. The target is the test database when TEST_DB_* is set,
    production otherwise. debug=True (the --debug flag of run_tool1.py) only
    logs what it would write.
    """
    target = "TEST database" if uses_test_db() else "PRODUCTION database"
    mode = "DEBUG, nothing is written" if debug else "rows will be UPDATED"
    logger.info(f"Tool 1 on the {target} ({mode})")

    while True:
        try:
            main(debug=debug)
        except Exception as e:  # noqa: BLE001
            logger.error(
                f"run failed, will retry next cycle: {format_exception_detail(e)}",
                exc_info=True,
            )

        next_time = datetime.now(tz=UTC).astimezone() + timedelta(
            seconds=POLL_INTERVAL_SECONDS
        )
        logger.info(
            f"sleeping {POLL_INTERVAL_SECONDS}s before next cycle, starting again at {next_time}"
        )
        time.sleep(POLL_INTERVAL_SECONDS)
