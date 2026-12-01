"""Structured logging configuration for PatchPilot Factory."""

import logging
import sys


def setup_logging(level_name: str = "INFO") -> None:
    """Configure application-wide console logging cleanly without secret exposure."""
    level = getattr(logging, level_name.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
        force=True,
    )
    logging.getLogger("uvicorn.access").setLevel(logging.INFO)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
