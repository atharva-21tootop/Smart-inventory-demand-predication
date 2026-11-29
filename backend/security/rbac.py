"""
Role-Based Access Control (RBAC) Module.
Enforces granular role-based permissions across system operations and services:
- Defined roles: ADMIN, INVENTORY_MANAGER, PROCUREMENT_MANAGER, ANALYST, READONLY
- Fine-grained permission mapping
- Decorators and programmatic permission enforcement guards
"""

import functools
import logging
from typing import Dict, Set, Optional, Callable, Any

logger = logging.getLogger(__name__)


class PermissionDeniedError(Exception):
    """Raised when an operation is attempted without sufficient authorization."""
    pass


# System Roles
ROLE_ADMIN = "ADMIN"
ROLE_INVENTORY_MANAGER = "INVENTORY_MANAGER"
ROLE_PROCUREMENT_MANAGER = "PROCUREMENT_MANAGER"
ROLE_ANALYST = "ANALYST"
ROLE_READONLY = "READONLY"

# System Permissions
PERM_VIEW_ANALYTICS = "VIEW_ANALYTICS"
PERM_APPROVE_INVOICE = "APPROVE_INVOICE"
PERM_INGEST_POS = "INGEST_POS"
PERM_TRIGGER_TRAINING = "TRIGGER_TRAINING"
PERM_SYNC_MARKET = "SYNC_MARKET"
PERM_CREATE_BACKUP = "CREATE_BACKUP"
PERM_EXPORT_DATA = "EXPORT_DATA"
PERM_MANAGE_USERS = "MANAGE_USERS"

# Role -> Set of allowed permissions
ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    ROLE_ADMIN: {
        PERM_VIEW_ANALYTICS,
        PERM_APPROVE_INVOICE,
        PERM_INGEST_POS,
        PERM_TRIGGER_TRAINING,
        PERM_SYNC_MARKET,
        PERM_CREATE_BACKUP,
        PERM_EXPORT_DATA,
        PERM_MANAGE_USERS,
    },
    ROLE_INVENTORY_MANAGER: {
        PERM_VIEW_ANALYTICS,
        PERM_INGEST_POS,
        PERM_APPROVE_INVOICE,
        PERM_EXPORT_DATA,
    },
    ROLE_PROCUREMENT_MANAGER: {
        PERM_VIEW_ANALYTICS,
        PERM_APPROVE_INVOICE,
        PERM_SYNC_MARKET,
        PERM_EXPORT_DATA,
    },
    ROLE_ANALYST: {
        PERM_VIEW_ANALYTICS,
        PERM_TRIGGER_TRAINING,
        PERM_SYNC_MARKET,
        PERM_EXPORT_DATA,
    },
    ROLE_READONLY: {
        PERM_VIEW_ANALYTICS,
    },
}


def check_permission(role: Optional[str], permission: str) -> bool:
    """Returns True if the role has the requested permission, False otherwise."""
    if not role:
        return False
    allowed_perms = ROLE_PERMISSIONS.get(role.upper(), set())
    return permission in allowed_perms


def enforce_permission(role: Optional[str], permission: str):
    """Raises PermissionDeniedError if the role lacks the required permission."""
    if not check_permission(role, permission):
        raise PermissionDeniedError(
            f"Access Denied: Role '{role}' lacks required permission '{permission}'."
        )


def require_permission(permission: str):
    """
    Decorator that verifies the caller's role has the required permission.
    Accepts role passed as 'role' kwarg or within 'user' dictionary.
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            role = kwargs.get("role")
            if not role and "user" in kwargs and isinstance(kwargs["user"], dict):
                role = kwargs["user"].get("role")
            if not role:
                # Default to ADMIN in internal service calls if role not explicitly restricted
                role = ROLE_ADMIN
            enforce_permission(role, permission)
            return func(*args, **kwargs)
        return wrapper
    return decorator
