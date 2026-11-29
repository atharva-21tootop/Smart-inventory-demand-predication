"""
Thread-safe PostgreSQL Connection Pool for SmartInventoryDemandPrediction.
Provides zero-external-dependency connection pooling using standard library queue and threading:
- Thread-safe connection checkout and checkin
- Configurable pool limits (min_size, max_size, checkout timeout)
- Live connection health checks (replaces dead sockets)
- Automatic context manager support
- Graceful shutdown and connection cleanup
"""

import os
import time
import queue
import logging
import threading
from contextlib import contextmanager
from typing import Optional, Dict, Any

import psycopg
from dotenv import load_dotenv
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

logger = logging.getLogger(__name__)


class ConnectionPool:
    """Thread-safe connection pool for PostgreSQL connections."""

    def __init__(
        self,
        min_connections: int = 2,
        max_connections: int = 10,
        timeout: float = 5.0,
        max_idle_seconds: float = 300.0,
        dbname: Optional[str] = None,
    ):
        self.min_connections = min_connections
        self.max_connections = max_connections
        self.timeout = timeout
        self.max_idle_seconds = max_idle_seconds
        self.dbname = dbname
        self._pool: queue.LifoQueue = queue.LifoQueue(maxsize=max_connections)
        self._lock = threading.Lock()
        self._allocated_count = 0
        self._closed = False

        # Pre-seed minimum connections
        for _ in range(self.min_connections):
            try:
                conn = self._create_new_connection()
                self._pool.put((conn, time.time()))
                self._allocated_count += 1
            except Exception as e:
                logger.warning("Failed to pre-seed connection in pool: %s", e)

    def _create_new_connection(self) -> psycopg.Connection:
        """Establishes a new PostgreSQL connection with timeout guards."""
        host = os.getenv("DB_HOST", "localhost")
        port = os.getenv("DB_PORT", "5432")
        db = self.dbname or os.getenv("DB_NAME", "smart_inventory")
        user = os.getenv("DB_USER", "postgres")
        password = os.getenv("DB_PASSWORD", "")

        if not password:
            raise RuntimeError("DB_PASSWORD is not set. Please check the project's .env file.")

        conn = psycopg.connect(
            host=host,
            port=port,
            dbname=db,
            user=user,
            password=password,
            connect_timeout=int(os.getenv("DB_CONNECT_TIMEOUT", "3")),
        )
        return conn

    def _is_connection_healthy(self, conn: psycopg.Connection) -> bool:
        """Verifies if a pooled connection is still alive."""
        if conn.closed:
            return False
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
                return cur.fetchone() is not None
        except Exception:
            return False

    def get_connection(self) -> psycopg.Connection:
        """
        Retrieves a healthy connection from the pool.
        Creates a new connection if the pool has capacity, or waits up to timeout.
        """
        if self._closed:
            raise RuntimeError("Cannot acquire connection: ConnectionPool is closed.")

        start_time = time.time()
        while time.time() - start_time < self.timeout:
            try:
                # Try getting an idle connection from the pool without blocking
                conn, checked_in_time = self._pool.get_nowait()
                # If connection has been idle too long or is dead, replace it
                if (time.time() - checked_in_time > self.max_idle_seconds) or not self._is_connection_healthy(conn):
                    try:
                        conn.close()
                    except Exception:
                        pass
                    conn = self._create_new_connection()
                return conn
            except queue.Empty:
                # Check if we can allocate a new connection within max limits
                with self._lock:
                    if self._allocated_count < self.max_connections:
                        conn = self._create_new_connection()
                        self._allocated_count += 1
                        return conn

                # Wait briefly before checking pool again
                time.sleep(0.05)

        raise TimeoutError(f"Connection pool exhausted. Unable to acquire connection within {self.timeout}s.")

    def release_connection(self, conn: psycopg.Connection, discard: bool = False):
        """Returns a connection back to the pool."""
        if self._closed or discard or conn.closed:
            try:
                conn.close()
            except Exception:
                pass
            with self._lock:
                self._allocated_count = max(0, self._allocated_count - 1)
            return

        try:
            # Ensure connection is in clean IDLE state
            if conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
                conn.rollback()
            self._pool.put_nowait((conn, time.time()))
        except (queue.Full, Exception):
            try:
                conn.close()
            except Exception:
                pass
            with self._lock:
                self._allocated_count = max(0, self._allocated_count - 1)

    @contextmanager
    def connection(self):
        """Context manager yielding a pooled connection and guaranteeing return upon exit."""
        conn = self.get_connection()
        try:
            yield conn
        except Exception:
            self.release_connection(conn, discard=True)
            raise
        else:
            self.release_connection(conn)

    def close_all(self):
        """Closes all connections in the pool."""
        with self._lock:
            self._closed = True
            while not self._pool.empty():
                try:
                    conn, _ = self._pool.get_nowait()
                    conn.close()
                except Exception:
                    pass
            self._allocated_count = 0

    def stats(self) -> Dict[str, Any]:
        """Returns pool telemetry metrics."""
        return {
            "dbname": self.dbname or os.getenv("DB_NAME", "smart_inventory"),
            "allocated_connections": self._allocated_count,
            "idle_connections": self._pool.qsize(),
            "max_connections": self.max_connections,
            "min_connections": self.min_connections,
            "is_closed": self._closed,
        }


# Global singleton pool instances by dbname
_POOLS: Dict[str, ConnectionPool] = {}
_POOL_LOCK = threading.Lock()


def get_global_pool(dbname: Optional[str] = None) -> ConnectionPool:
    """Returns or initializes the global connection pool for the specified database."""
    target_db = dbname or os.getenv("DB_NAME", "smart_inventory")
    with _POOL_LOCK:
        if target_db not in _POOLS or _POOLS[target_db]._closed:
            _POOLS[target_db] = ConnectionPool(dbname=target_db)
        return _POOLS[target_db]
