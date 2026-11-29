"""Security package for authentication, authorization, RBAC, and input validation."""

from .auth_service import AuthService, hash_password, verify_password
from .rbac import (
    check_permission,
    enforce_permission,
    require_permission,
    PermissionDeniedError,
    ROLE_ADMIN,
    ROLE_INVENTORY_MANAGER,
    ROLE_PROCUREMENT_MANAGER,
    ROLE_ANALYST,
    ROLE_READONLY,
)
from .input_validator import (
    validate_file_upload,
    sanitize_filename,
    validate_date_string,
    validate_positive_numeric,
    sanitize_log_message,
    SecurityValidationError,
)

__all__ = [
    "AuthService",
    "hash_password",
    "verify_password",
    "check_permission",
    "enforce_permission",
    "require_permission",
    "PermissionDeniedError",
    "ROLE_ADMIN",
    "ROLE_INVENTORY_MANAGER",
    "ROLE_PROCUREMENT_MANAGER",
    "ROLE_ANALYST",
    "ROLE_READONLY",
    "validate_file_upload",
    "sanitize_filename",
    "validate_date_string",
    "validate_positive_numeric",
    "sanitize_log_message",
    "SecurityValidationError",
]
