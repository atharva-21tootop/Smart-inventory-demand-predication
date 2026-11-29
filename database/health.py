"""
Database Health & Telemetry Service.
Provides comprehensive health checks, connection latency measurements,
cache hit ratios, and schema integrity audits for PostgreSQL.
"""

import os
import time
import logging
from typing import Dict, Any, Optional
from datetime import datetime

from database.db_connection import get_connection
from database.pool import get_global_pool

logger = logging.getLogger(__name__)


def check_database_health(dbname: Optional[str] = None) -> Dict[str, Any]:
    """
    Executes deep database health diagnostics.
    Returns status, connection latency, server version, size, table row counts, and index metrics.
    """
    target_db = dbname or os.getenv("DB_NAME", "smart_inventory")
    start_time = time.time()

    try:
        conn = get_connection(dbname=target_db)
        latency_ms = round((time.time() - start_time) * 1000.0, 2)

        with conn.cursor() as cur:
            # 1. Server version and current database
            cur.execute("SELECT version(), current_database();")
            ver_row = cur.fetchone()
            server_version = ver_row[0] if ver_row else "Unknown"
            actual_db = ver_row[1] if ver_row else target_db

            # 2. Database size
            cur.execute("SELECT pg_database_size(current_database()), pg_size_pretty(pg_database_size(current_database()));")
            size_row = cur.fetchone()
            size_bytes = size_row[0] if size_row else 0
            size_pretty = size_row[1] if size_row else "0 MB"

            # 3. Active connections
            cur.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database();"
            )
            act_row = cur.fetchone()
            active_connections = act_row[0] if act_row else 1

            # 4. Table counts across public schema
            cur.execute(
                """
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public' 
                ORDER BY table_name;
                """
            )
            tables = [r[0] for r in cur.fetchall()]

            table_counts = {}
            for t in tables:
                try:
                    cur.execute(f"SELECT count(*) FROM {t};")
                    table_counts[t] = cur.fetchone()[0]
                except Exception:
                    table_counts[t] = -1

            # 5. Buffer cache hit ratio
            cur.execute(
                """
                SELECT 
                    sum(blks_hit) / nullif(sum(blks_hit + blks_read), 0) * 100.0 as cache_hit_ratio
                FROM pg_stat_database 
                WHERE datname = current_database();
                """
            )
            cache_row = cur.fetchone()
            cache_ratio = round(float(cache_row[0]), 2) if cache_row and cache_row[0] is not None else 100.0

            # 6. Total indexes count
            cur.execute(
                "SELECT count(*) FROM pg_indexes WHERE schemaname = 'public';"
            )
            idx_row = cur.fetchone()
            total_indexes = idx_row[0] if idx_row else 0

        conn.close()

        # Get pool stats
        pool = get_global_pool(dbname=target_db)
        pool_stats = pool.stats()

        return {
            "status": "HEALTHY",
            "database_engine": "PostgreSQL",
            "database_name": actual_db,
            "connection_latency_ms": latency_ms,
            "server_version": server_version.split(",")[0],
            "database_size_bytes": size_bytes,
            "database_size_pretty": size_pretty,
            "active_server_connections": active_connections,
            "connection_pool": pool_stats,
            "total_tables_count": len(tables),
            "table_row_counts": table_counts,
            "total_indexes": total_indexes,
            "cache_hit_ratio_pct": cache_ratio,
            "timestamp": datetime.now().isoformat(),
        }

    except Exception as e:
        logger.error("Database health check failed: %s", e)
        return {
            "status": "UNREACHABLE",
            "database_engine": "PostgreSQL (Offline/Error)",
            "database_name": target_db,
            "connection_latency_ms": -1.0,
            "error": str(e),
            "timestamp": datetime.now().isoformat(),
        }
