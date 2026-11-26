"""Structured logging with automatic secret redaction."""

from __future__ import annotations

import logging
import re
import sys


_SECRET_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-_\.]+", re.IGNORECASE),
    re.compile(r"(sk-[A-Za-z0-9\-_]{8,})"),
    re.compile(r"(api[_-]?key[\"']?\s*[:=]\s*[\"']?)([A-Za-z0-9\-_]{8,})", re.IGNORECASE),
]


class SecretRedactionFilter(logging.Filter):
    """Redact credential-like substrings from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        redacted = msg
        for pattern in _SECRET_PATTERNS:
            if pattern.groups >= 2:
                redacted = pattern.sub(r"\1***REDACTED***", redacted)
            elif pattern.groups == 1:
                redacted = pattern.sub(
                    lambda m: f"{m.group(1)}***REDACTED***" if m.group(1).lower().startswith("bearer") else "***REDACTED***",
                    redacted,
                )
        if redacted != msg:
            record.msg = redacted
            record.args = ()
        return True


def get_logger(name: str = "forgeai") -> logging.Logger:
    """Return a configured logger with secret redaction enabled."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        handler.addFilter(SecretRedactionFilter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
