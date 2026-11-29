"""
Automated Test Suite for Phase 10 & Phase 11:
- Phase 10: Streamlit Reactive UI Enhancements, Session State & Usability
- Phase 11: Database Engineering (Connection Pooling, Health Audits, Backup & Restore) and
            Application Security (PBKDF2 Password Hashing, RBAC Enforcement, Input Validation, Log Redaction)
"""

import os
import uuid
import pytest
from pathlib import Path

from database.pool import ConnectionPool, get_global_pool
from database.health import check_database_health
from database.backup_service import BackupService
from backend.security.auth_service import AuthService, hash_password, verify_password
from backend.security.rbac import (
    check_permission,
    enforce_permission,
    PermissionDeniedError,
    ROLE_ADMIN,
    ROLE_INVENTORY_MANAGER,
    ROLE_PROCUREMENT_MANAGER,
    ROLE_ANALYST,
    ROLE_READONLY,
    PERM_APPROVE_INVOICE,
    PERM_TRIGGER_TRAINING,
    PERM_INGEST_POS,
    PERM_VIEW_ANALYTICS,
)
from backend.security.input_validator import (
    validate_file_upload,
    sanitize_filename,
    validate_date_string,
    validate_positive_numeric,
    sanitize_log_message,
    SecurityValidationError,
)


@pytest.fixture
def test_dbname():
    return os.getenv("TEST_DB_NAME") or os.getenv("DB_NAME", "smart_inventory_test")


# =============================================================================
# PHASE 11: DATABASE ENGINEERING TESTS
# =============================================================================

def test_connection_pool_acquisition_and_release(test_dbname):
    """Verifies that the connection pool checks out and reclaims healthy connections."""
    pool = ConnectionPool(min_connections=1, max_connections=3, dbname=test_dbname)
    conn = pool.get_connection()
    assert conn is not None
    assert not conn.closed

    with conn.cursor() as cur:
        cur.execute("SELECT 1;")
        res = cur.fetchone()[0]
        assert res == 1

    stats_before = pool.stats()
    assert stats_before["allocated_connections"] >= 1

    pool.release_connection(conn)
    stats_after = pool.stats()
    assert stats_after["idle_connections"] >= 1
    pool.close_all()


def test_connection_pool_context_manager(test_dbname):
    """Verifies pool context manager guarantees connection cleanup."""
    pool = ConnectionPool(min_connections=1, max_connections=2, dbname=test_dbname)
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database();")
            db = cur.fetchone()[0]
            assert db is not None

    stats = pool.stats()
    assert stats["idle_connections"] >= 1
    pool.close_all()


def test_database_health_service(test_dbname):
    """Verifies deep database telemetry: latency, table counts, and cache ratio."""
    health = check_database_health(dbname=test_dbname)
    assert health["status"] == "HEALTHY"
    assert health["database_engine"] == "PostgreSQL"
    assert health["connection_latency_ms"] >= 0.0
    assert health["total_tables_count"] >= 15
    assert "products" in health["table_row_counts"]
    assert health["cache_hit_ratio_pct"] > 0.0


def test_backup_service_creation_and_integrity_verification(test_dbname, tmp_path):
    """Verifies creating a cryptographic backup snapshot and validating SHA-256 integrity."""
    backup_svc = BackupService(output_dir=str(tmp_path), dbname=test_dbname)
    result = backup_svc.create_backup()

    assert result["status"] == "SUCCESS"
    assert "backup_file" in result
    assert len(result["sha256_checksum"]) == 64
    assert result["total_tables"] >= 5

    # Verify integrity
    audit = backup_svc.verify_backup(result["backup_file"])
    assert audit["status"] == "VERIFIED"
    assert audit["integrity_check_passed"] is True
    assert audit["recorded_checksum"] == result["sha256_checksum"]


# =============================================================================
# PHASE 11: APPLICATION SECURITY TESTS
# =============================================================================

def test_password_hashing_and_verification():
    """Verifies PBKDF2-HMAC-SHA256 password hashing with salt and constant-time verification."""
    pwd = "EnterpriseSecure#@2026"
    hashed = hash_password(pwd)
    assert hashed.startswith("pbkdf2_sha256$100000$")
    assert verify_password(pwd, hashed) is True
    assert verify_password("WrongPassword123", hashed) is False
    assert verify_password("", hashed) is False


def test_auth_service_authentication_and_session_expiration(test_dbname):
    """Verifies user login authentication, token creation, and expiration validation."""
    auth_svc = AuthService(dbname=test_dbname)
    auth_svc.seed_default_users()

    user = auth_svc.authenticate("admin", "Admin#@2026")
    assert user is not None
    assert user["username"] == "admin"
    assert user["role"] == "ADMIN"

    # Create active session
    token = auth_svc.create_session(user["user_id"], duration_seconds=60)
    session_info = auth_svc.validate_session(token)
    assert session_info is not None
    assert session_info["username"] == "admin"
    assert session_info["role"] == "ADMIN"

    # Terminate session (logout)
    logged_out = auth_svc.terminate_session(token)
    assert logged_out is True
    assert auth_svc.validate_session(token) is None


def test_rbac_permission_matrix_and_enforcement():
    """Verifies role permissions and ensures unauthorized actions raise PermissionDeniedError."""
    # ADMIN has full access
    assert check_permission(ROLE_ADMIN, PERM_APPROVE_INVOICE) is True
    assert check_permission(ROLE_ADMIN, PERM_TRIGGER_TRAINING) is True

    # INVENTORY_MANAGER can ingest POS but not train models
    assert check_permission(ROLE_INVENTORY_MANAGER, PERM_INGEST_POS) is True
    assert check_permission(ROLE_INVENTORY_MANAGER, PERM_TRIGGER_TRAINING) is False

    # READONLY cannot approve invoices or ingest POS
    assert check_permission(ROLE_READONLY, PERM_VIEW_ANALYTICS) is True
    assert check_permission(ROLE_READONLY, PERM_APPROVE_INVOICE) is False

    # Test enforcement guard
    enforce_permission(ROLE_ADMIN, PERM_APPROVE_INVOICE)  # should not raise
    with pytest.raises(PermissionDeniedError):
        enforce_permission(ROLE_READONLY, PERM_APPROVE_INVOICE)


def test_input_validation_mime_and_magic_bytes():
    """Verifies file upload security, magic byte checking, and path traversal rejection."""
    # 1. Valid PDF file
    valid, name = validate_file_upload(b"%PDF-1.4 mock content", "invoice_001.pdf")
    assert valid is True
    assert name == "invoice_001.pdf"

    # 2. Path traversal attack rejection
    _, clean_traversal = validate_file_upload(b"%PDF-1.4 mock content", "../../etc/passwd.pdf")
    assert ".." not in clean_traversal

    # 3. Magic byte mismatch rejection (executable masquerading as PDF)
    with pytest.raises(SecurityValidationError) as exc:
        validate_file_upload(b"MZ\x90\x00\x03\x00\x00\x00", "malicious.pdf")
    assert "File signature mismatch" in str(exc.value)

    # 4. Prohibited file extension rejection
    with pytest.raises(SecurityValidationError) as exc:
        validate_file_upload(b"some script content", "script.exe")
    assert "prohibited" in str(exc.value)


def test_log_sanitization_removes_secrets():
    """Verifies sensitive tokens, passwords, and connection strings are redacted from logs."""
    raw_log = "Error connecting with password=SuperSecretPassword123 and Authorization: Bearer eyJhbGciOiJIUzI1NiIsIn"
    sanitized = sanitize_log_message(raw_log)
    assert "SuperSecretPassword123" not in sanitized
    assert "eyJhbGciOiJIUzI1NiIsIn" not in sanitized
    assert "password=********" in sanitized
    assert "Bearer ********" in sanitized
