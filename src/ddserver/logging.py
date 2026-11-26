# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Logging configuration

All loggers of ddserver are below `ddserver`. They get one handler, which
writes to stderr. Under systemd, stderr goes to the journal.
"""

import logging
import os
import sys

_PRIORITIES = {
    logging.DEBUG: 7,
    logging.INFO: 6,
    logging.WARNING: 4,
    logging.ERROR: 3,
}


class JournalFormatter(logging.Formatter):
    """Put the syslog priority in front of every line of a message.

    journald stores each line as an entry of its own, so the lines
    of a traceback need the prefix as well.
    """

    def format(self, record: logging.LogRecord) -> str:
        priority = _PRIORITIES.get(record.levelno, 6)
        text = super().format(record)

        return "\n".join(f"<{priority}>{line}" for line in text.splitlines())


def setup(level: str) -> None:
    """Send the messages of ddserver to stderr."""
    handler = logging.StreamHandler(sys.stderr)

    # Log to systemd journal
    if _stderr_is_journal():
        handler.setFormatter(JournalFormatter("%(name)s: %(message)s"))

    # Log to terminal
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)s %(name)s: %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
        )

    logger = logging.getLogger("ddserver")
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(level.upper())


def _stderr_is_journal() -> bool:
    """Return whether stderr is connected to the journal.

    systemd names the streams device/inode in `JOURNAL_STREAM`. A process
    started from a shell may inherit the variable, but not the stream.
    """
    stream = os.environ.get("JOURNAL_STREAM", "")

    try:
        stat = os.fstat(sys.stderr.fileno())
    except (OSError, ValueError, AttributeError):
        return False

    return stream == f"{stat.st_dev}:{stat.st_ino}"
