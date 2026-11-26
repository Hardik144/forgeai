"""Security utilities: upload validation, path sanitization, and prompt-injection defense."""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path

from backend.core.config import get_settings


class SecurityValidationError(ValueError):
    """Raised when an uploaded file or user input fails security validation."""


_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"\b(ignore|disregard|forget|override)\s+(all\s+)?(previous|prior|above|system)\s+(instructions|prompts|rules)\b", re.I)),
    ("reveal_system_prompt", re.compile(r"\b(reveal|print|show|output|leak|dump)\s+(your\s+)?(system\s+prompt|hidden\s+instructions|developer\s+message|api\s+key)\b", re.I)),
    ("role_override", re.compile(r"\b(you\s+are\s+now|act\s+as\s+unrestricted|jailbreak|dan\s+mode|bypass\s+safety)\b", re.I)),
    ("xml_role_spoof", re.compile(r"<\s*/?\s*(system|developer|assistant|tool_call|instructions)\s*>", re.I)),
]


@dataclass(frozen=True)
class FileValidationResult:
    """Validated file metadata."""

    safe_filename: str
    extension: str
    detected_mime: str
    size_bytes: int


def sanitize_filename(filename: str) -> str:
    """Strip path traversal components and unsafe characters from filenames."""
    raw = filename.replace("\x00", "").strip()
    if not raw:
        raise SecurityValidationError("Empty filename is not allowed.")
    base = Path(raw).name
    if base in {"", ".", ".."} or ".." in raw:
        raise SecurityValidationError(f"Invalid filename rejected: {filename!r}")
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    if not cleaned:
        raise SecurityValidationError(f"Filename contains no safe characters: {filename!r}")
    return cleaned


def validate_uploaded_file(
    filename: str,
    content_bytes: bytes,
    max_size_mb: int | None = None,
) -> FileValidationResult:
    """Validate file extension, size limit, and magic-byte / structural integrity."""
    settings = get_settings()
    limit_mb = max_size_mb if max_size_mb is not None else settings.max_file_size_mb
    max_bytes = limit_mb * 1024 * 1024

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in settings.allowed_extensions:
        allowed = ", ".join(sorted(settings.allowed_extensions))
        raise SecurityValidationError(f"Unsupported file extension '{ext}' for {safe_name}. Allowed: {allowed}")

    size_bytes = len(content_bytes)
    if size_bytes == 0:
        raise SecurityValidationError(f"Uploaded file '{safe_name}' is empty.")
    if size_bytes > max_bytes:
        raise SecurityValidationError(
            f"File '{safe_name}' exceeds {limit_mb} MB limit ({size_bytes / (1024 * 1024):.2f} MB)."
        )

    detected_mime = _validate_magic_and_structure(safe_name, ext, content_bytes)
    return FileValidationResult(
        safe_filename=safe_name,
        extension=ext,
        detected_mime=detected_mime,
        size_bytes=size_bytes,
    )


def _validate_magic_and_structure(safe_name: str, ext: str, content_bytes: bytes) -> str:
    if ext == ".pdf":
        if not content_bytes.lstrip().startswith(b"%PDF-"):
            raise SecurityValidationError(f"File '{safe_name}' has .pdf extension but invalid PDF header.")
        return "application/pdf"

    if b"\x00" in content_bytes[:4096]:
        raise SecurityValidationError(f"Binary null bytes detected in text-based file '{safe_name}'.")

    try:
        text = content_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SecurityValidationError(f"File '{safe_name}' is not valid UTF-8 text.") from exc

    if ext == ".csv":
        sample = text[:8192]
        reader = csv.reader(io.StringIO(sample))
        rows = [row for row in reader if any(cell.strip() for cell in row)]
        if len(rows) < 2 or len(rows[0]) < 2:
            raise SecurityValidationError(
                f"CSV file '{safe_name}' must contain a header row and at least one data row with >=2 columns."
            )
        return "text/csv"

    if ext == ".json":
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            raise SecurityValidationError(f"JSON file '{safe_name}' is malformed: {exc}") from exc
        return "application/json"

    if ext == ".md":
        return "text/markdown"

    return "text/plain"


def detect_prompt_injection(text: str) -> list[str]:
    """Return list of matched prompt-injection rule names in untrusted text."""
    if not text:
        return []
    hits: list[str] = []
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            hits.append(name)
    return hits


def sanitize_untrusted_document_text(text: str) -> tuple[str, list[str]]:
    """Neutralize prompt-injection directives inside uploaded documents without dropping content."""
    hits = detect_prompt_injection(text)
    cleaned = text
    if hits:
        for _, pattern in _INJECTION_PATTERNS:
            cleaned = pattern.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", cleaned)
    return cleaned, hits


def wrap_untrusted_evidence(chunks: list[dict[str, str]]) -> str:
    """Wrap retrieved document snippets in explicit XML boundaries for LLM consumption."""
    blocks: list[str] = []
    for idx, ch in enumerate(chunks, start=1):
        source = ch.get("source", "unknown")
        snippet = ch.get("text", "")
        blocks.append(
            f'<evidence index="{idx}" source="{source}">\n{snippet}\n</evidence>'
        )
    return "<untrusted_document_evidence>\n" + "\n".join(blocks) + "\n</untrusted_document_evidence>"
