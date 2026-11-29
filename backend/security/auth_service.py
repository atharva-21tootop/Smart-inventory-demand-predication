"""
Authentication and Session Management Service.
Provides cryptographic password hashing, user authentication, and secure session management:
- PBKDF2-HMAC-SHA256 password hashing with 100,000 iterations and salt
- Constant-time password verification to prevent timing attacks
- Cryptographically secure 256-bit session token generation
- Session validation with automatic expiration checks
- Seed user accounts for enterprise roles
"""

import os
import hmac
import time
import secrets
import hashlib
import logging
from typing import Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
import psycopg

from database.db_connection import get_connection

logger = logging.getLogger(__name__)

PBKDF2_ITERATIONS = 100_000
DEFAULT_SESSION_DURATION_SECONDS = 3600  # 1 hour


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    """
    Hashes a plaintext password using PBKDF2-HMAC-SHA256 with 100,000 rounds.
    Returns format: pbkdf2_sha256$iterations$salt_hex$hash_hex
    """
    if not password:
        raise ValueError("Password cannot be empty.")
    salt_bytes = salt or os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt_bytes.hex()}${key.hex()}"


def verify_password(password: str, encoded_hash: str) -> bool:
    """
    Verifies a plaintext password against a stored PBKDF2-HMAC-SHA256 hash in constant time.
    """
    if not password or not encoded_hash:
        return False
    try:
        parts = encoded_hash.split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return False
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected_key = bytes.fromhex(parts[3])

        computed_key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(computed_key, expected_key)
    except Exception:
        return False


class AuthService:
    """Authentication and session management controller."""

    def __init__(self, dbname: Optional[str] = None):
        self.dbname = dbname

    def seed_default_users(self):
        """Initializes default enterprise role users if not present."""
        default_users = [
            ("admin", "Admin#@2026", "ADMIN"),
            ("inventory_mgr", "InvMgr#@2026", "INVENTORY_MANAGER"),
            ("procurement_mgr", "ProcMgr#@2026", "PROCUREMENT_MANAGER"),
            ("analyst", "Analyst#@2026", "ANALYST"),
            ("viewer", "Viewer#@2026", "READONLY"),
        ]

        conn = get_connection(dbname=self.dbname)
        try:
            with conn.cursor() as cur:
                # Ensure users table has role column
                cur.execute(
                    """
                    ALTER TABLE users ADD COLUMN IF NOT EXISTS role VARCHAR(30) DEFAULT 'ANALYST';
                    """
                )
                for username, pwd, role in default_users:
                    cur.execute("SELECT user_id FROM users WHERE username = %s;", (username,))
                    if not cur.fetchone():
                        pwd_hash = hash_password(pwd)
                        cur.execute(
                            """
                            INSERT INTO users (username, password_hash, status, role)
                            VALUES (%s, %s, 'active', %s);
                            """,
                            (username, pwd_hash, role),
                        )
                conn.commit()
        finally:
            conn.close()

    def authenticate(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        """
        Authenticates username and password against the users database.
        Returns user dictionary if credentials are valid, None otherwise.
        """
        self.seed_default_users()
        conn = get_connection(dbname=self.dbname)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT user_id, username, password_hash, status, role FROM users WHERE username = %s;",
                    (username,),
                )
                row = cur.fetchone()
                if not row:
                    return None

                user_id, uname, pwd_hash, status, role = row
                if status != "active":
                    logger.warning("Authentication rejected: User %s is not active (%s).", username, status)
                    return None

                if verify_password(password, pwd_hash):
                    return {
                        "user_id": user_id,
                        "username": uname,
                        "role": role or "ANALYST",
                        "status": status,
                    }
                return None
        finally:
            conn.close()

    def create_session(self, user_id: int, duration_seconds: int = DEFAULT_SESSION_DURATION_SECONDS) -> str:
        """
        Generates a cryptographically secure session token and saves it in the sessions table.
        """
        token = secrets.token_urlsafe(32)
        expires_at = datetime.now() + timedelta(seconds=duration_seconds)

        conn = get_connection(dbname=self.dbname)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO sessions (user_id, token, expires_at)
                    VALUES (%s, %s, %s);
                    """,
                    (user_id, token, expires_at),
                )
                conn.commit()
            return token
        finally:
            conn.close()

    def validate_session(self, token: str) -> Optional[Dict[str, Any]]:
        """
        Validates a session token. Returns user info if active and unexpired, None otherwise.
        """
        if not token:
            return None

        conn = get_connection(dbname=self.dbname)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT s.session_id, s.user_id, s.expires_at, u.username, u.role, u.status
                    FROM sessions s
                    JOIN users u ON s.user_id = u.user_id
                    WHERE s.token = %s;
                    """,
                    (token,),
                )
                row = cur.fetchone()
                if not row:
                    return None

                session_id, user_id, expires_at, username, role, status = row
                # Verify expiration
                if datetime.now() > expires_at or status != "active":
                    return None

                return {
                    "session_id": str(session_id),
                    "user_id": user_id,
                    "username": username,
                    "role": role or "ANALYST",
                    "expires_at": expires_at.isoformat(),
                }
        finally:
            conn.close()

    def terminate_session(self, token: str) -> bool:
        """Invalidates a session token (logout)."""
        if not token:
            return False
        conn = get_connection(dbname=self.dbname)
        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM sessions WHERE token = %s;", (token,))
                deleted = cur.rowcount > 0
                conn.commit()
                return deleted
        finally:
            conn.close()
