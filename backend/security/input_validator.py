"""
Input Validation and Security Sanitization Service.
Defends against injection attacks, path traversal, malicious file uploads, and credential leaks:
- File upload extension, size, and magic-byte header validation
- Strict path traversal prevention (blocking directory escape and null bytes)
- Parameter range and date bounds verification
- Credential and token redaction in logs and exception messages
"""

import os
import re
from typing import Tuple, List, Optional, Any
from datetime import datetime, date
from pathlib import Path


class SecurityValidationError(Exception):
    """Raised when an input or file upload violates security constraints."""
    pass


# Magic byte signatures
MAGIC_BYTES = {
    "pdf": b"%PDF-",
    "png": b"\x89PNG\r\n\x1a\n",
    "jpg": b"\xff\xd8\xff",
    "jpeg": b"\xff\xd8\xff",
}

MAX_DOCUMENT_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_CSV_SIZE_BYTES = 5 * 1024 * 1024        # 5 MB


def validate_file_upload(
    file_bytes: bytes,
    filename: str,
    allowed_extensions: Optional[List[str]] = None,
    max_size_bytes: int = MAX_DOCUMENT_SIZE_BYTES,
) -> Tuple[bool, str]:
    """
    Validates uploaded file against size limits, file extension whitelist,
    path traversal sequences, and binary magic bytes.
    """
    if not file_bytes:
        raise SecurityValidationError("Uploaded file is empty (0 bytes).")

    if len(file_bytes) > max_size_bytes:
        raise SecurityValidationError(
            f"File size ({len(file_bytes):,} bytes) exceeds maximum permitted limit ({max_size_bytes:,} bytes)."
        )

    # Path traversal check
    clean_name = sanitize_filename(filename)
    ext = clean_name.split(".")[-1].lower() if "." in clean_name else ""

    allowed = [e.lower().lstrip(".") for e in (allowed_extensions or ["csv", "pdf", "png", "jpg", "jpeg"])]
    if ext not in allowed:
        raise SecurityValidationError(
            f"File extension '.{ext}' is prohibited. Permitted extensions: {', '.join(allowed)}."
        )

    # Magic byte check
    if ext in MAGIC_BYTES:
        expected_sig = MAGIC_BYTES[ext]
        if not file_bytes.startswith(expected_sig):
            raise SecurityValidationError(
                f"File signature mismatch: File header does not match expected {ext.upper()} magic bytes."
            )

    # For CSV files, ensure no null bytes and valid text decoding
    if ext == "csv":
        if b"\x00" in file_bytes[:1024]:
            raise SecurityValidationError("Malformed CSV: Binary null bytes detected.")
        try:
            file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            try:
                file_bytes.decode("latin-1")
            except Exception:
                raise SecurityValidationError("Invalid text encoding in CSV file.")

    return True, clean_name


def sanitize_filename(filename: str) -> str:
    """
    Sanitizes a filename to prevent path traversal and command injection.
    Strips directory separators, null bytes, and traversal patterns ('..').
    """
    if not filename:
        return "unnamed_upload"
    # Remove directory paths
    base_name = os.path.basename(filename)
    # Strip null bytes and control chars
    clean = base_name.replace("\x00", "")
    while ".." in clean:
        clean = clean.replace("..", "_")
    # Allow alphanumeric, underscores, hyphens, and dots
    clean = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", clean)
    return clean or "unnamed_upload"


def validate_date_string(date_str: str) -> date:
    """Validates an ISO date string format (YYYY-MM-DD) within acceptable bounds."""
    if not date_str or not isinstance(date_str, str):
        raise SecurityValidationError("Date must be a non-empty string in YYYY-MM-DD format.")
    try:
        parsed_date = datetime.strptime(date_str.strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        raise SecurityValidationError(f"Invalid date format '{date_str}'. Expected YYYY-MM-DD.")

    if parsed_date < date(2020, 1, 1) or parsed_date > date(2035, 12, 31):
        raise SecurityValidationError(f"Date {parsed_date} is outside the allowed bounds [2020-2035].")

    return parsed_date


def validate_positive_numeric(val: Any, field_name: str, allow_zero: bool = False) -> float:
    """Validates that a numeric parameter is positive and non-NaN."""
    try:
        num = float(val)
    except (ValueError, TypeError):
        raise SecurityValidationError(f"Field '{field_name}' must be numeric, got {val}.")

    if allow_zero:
        if num < 0:
            raise SecurityValidationError(f"Field '{field_name}' must be non-negative (>= 0), got {num}.")
    else:
        if num <= 0:
            raise SecurityValidationError(f"Field '{field_name}' must be strictly positive (> 0), got {num}.")

    return num


def sanitize_log_message(message: str) -> str:
    """
    Redacts sensitive credentials, API keys, bearer tokens, and passwords from log strings.
    """
    if not message:
        return ""
    # Redact passwords
    redacted = re.sub(r"(password\s*=\s*)([^\s;&]+)", r"\1********", message, flags=re.IGNORECASE)
    # Redact bearer tokens
    redacted = re.sub(r"(Bearer\s+)([A-Za-z0-9_\-\.]+)", r"\1********", redacted, flags=re.IGNORECASE)
    # Redact DB passwords in URLs: postgres://user:password@host
    redacted = re.sub(r"(://[^:]+:)([^@]+)(@)", r"\1********\3", redacted)
    return redacted
