"""
Production Health Check & Smoke Test Diagnostic Script for SmartInventoryDemandPrediction.

Performs comprehensive operational readiness diagnostics:
1. Database connectivity, ping latency, connection pool state, and core table row counts.
2. Fallback data availability (bundled CSVs in data/raw_43).
3. ML Model Registry status, active model artifact integrity (SHA-256), and dummy inference readiness.
4. Storage directory write permissions (artifacts, backups, reports).
5. Optional Streamlit web server liveness probe (_stcore/health).

Usage:
    python scripts/health_check.py              # Full diagnostic report to stdout
    python scripts/health_check.py --smoke      # Exit 0 if HEALTHY/DEGRADED, 1 if UNHEALTHY
    python scripts/health_check.py --strict     # Exit 1 if primary database is unreachable
    python scripts/health_check.py --json       # Output JSON payload for monitoring tools
    python scripts/health_check.py --check-web  # Also probe Streamlit web endpoint (default port 8501)
"""

import os
import sys
import time
import json
import hashlib
import argparse
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, Any, Optional

# Ensure project root is on Python path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")


def compute_file_sha256(filepath: Path) -> str:
    """Calculates SHA-256 hash of a file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def check_database() -> Dict[str, Any]:
    """Inspects PostgreSQL connectivity, pool status, and core table row counts."""
    db_result = {
        "status": "UNKNOWN",
        "primary_database": "PostgreSQL",
        "latency_ms": None,
        "details": {},
        "tables": {},
        "error": None
    }
    start = time.time()
    try:
        from database.db_connection import get_connection
        target_db = os.getenv("DB_NAME", "smart_inventory")
        conn = get_connection(dbname=target_db)
        latency = round((time.time() - start) * 1000.0, 2)
        db_result["latency_ms"] = latency

        with conn.cursor() as cur:
            cur.execute("SELECT version(), current_database();")
            ver_row = cur.fetchone()
            cur.execute("SELECT pg_size_pretty(pg_database_size(current_database()));")
            size_row = cur.fetchone()

            db_result["details"] = {
                "server_version": ver_row[0].split(",")[0] if ver_row else "Unknown",
                "database_name": ver_row[1] if ver_row else target_db,
                "database_size": size_row[0] if size_row else "Unknown"
            }

            # Check core tables
            core_tables = [
                "categories", "products", "sales", "inventory",
                "suppliers", "purchase_orders", "pos_transactions"
            ]
            for tbl in core_tables:
                try:
                    cur.execute(f"SELECT count(*) FROM {tbl};")
                    cnt = cur.fetchone()[0]
                    db_result["tables"][tbl] = cnt
                except Exception:
                    db_result["tables"][tbl] = "MISSING_OR_ERROR"

        conn.close()
        db_result["status"] = "HEALTHY"
    except Exception as e:
        db_result["status"] = "UNREACHABLE"
        db_result["error"] = str(e)

        # Check offline CSV fallback
        data_dir = Path(os.getenv("DATA_DIR", "data/raw_43"))
        if not data_dir.is_absolute():
            data_dir = PROJECT_ROOT / data_dir

        if data_dir.exists() and any(data_dir.glob("*.csv")):
            db_result["fallback_data"] = {
                "available": True,
                "path": str(data_dir),
                "csv_count": len(list(data_dir.glob("*.csv")))
            }
        else:
            db_result["fallback_data"] = {"available": False}

    return db_result


def check_model_registry() -> Dict[str, Any]:
    """Inspects Model Registry, active model artifact, integrity hash, and inference capability."""
    ml_result = {
        "status": "UNKNOWN",
        "registry_file": False,
        "active_model_version": None,
        "artifact_file": None,
        "artifact_exists": False,
        "sha256": None,
        "inference_ready": False,
        "error": None
    }
    models_dir = PROJECT_ROOT / "artifacts" / "models"
    registry_file = models_dir / "model_registry.json"

    if not registry_file.exists():
        ml_result["status"] = "UNINITIALIZED"
        ml_result["error"] = "model_registry.json not found in artifacts/models/"
        return ml_result

    ml_result["registry_file"] = True
    try:
        with open(registry_file, "r", encoding="utf-8") as f:
            reg_data = json.load(f)

        active_version = reg_data.get("active_model_version")
        ml_result["active_model_version"] = active_version

        active_entry = None
        for m in reg_data.get("registered_models", []):
            if m.get("version") == active_version and m.get("status") == "ACTIVE":
                active_entry = m
                break

        if not active_entry:
            ml_result["status"] = "NO_ACTIVE_MODEL"
            ml_result["error"] = f"Active version '{active_version}' has no ACTIVE record."
            return ml_result

        ml_result["artifact_file"] = active_entry.get("artifact_file")
        artifact_path = models_dir / active_entry.get("artifact_file", "")

        if not artifact_path.exists():
            ml_result["status"] = "MISSING_ARTIFACT"
            ml_result["error"] = f"Artifact file '{artifact_path}' does not exist on disk."
            return ml_result

        ml_result["artifact_exists"] = True
        ml_result["sha256"] = compute_file_sha256(artifact_path)

        # Test dummy inference using ModelRegistry service
        from ml.registry.model_registry import ModelRegistry
        registry = ModelRegistry(str(models_dir))
        model, meta = registry.get_active_model()
        registry.validate_model_artifact(model)

        ml_result["inference_ready"] = True
        ml_result["model_name"] = meta.get("model_name")
        ml_result["metrics"] = meta.get("evaluation_metrics", {})
        ml_result["status"] = "HEALTHY"

    except Exception as e:
        ml_result["status"] = "ERROR"
        ml_result["error"] = str(e)

    return ml_result


def check_directories() -> Dict[str, Any]:
    """Inspects essential directories for read/write access."""
    target_dirs = [
        PROJECT_ROOT / "artifacts",
        PROJECT_ROOT / "artifacts" / "models",
        PROJECT_ROOT / "artifacts" / "plots",
        PROJECT_ROOT / "artifacts" / "reports",
        PROJECT_ROOT / "database" / "backups"
    ]
    dir_results = {}
    all_writable = True

    for d in target_dirs:
        try:
            d.mkdir(parents=True, exist_ok=True)
            # Test write
            test_file = d / ".health_check_write_test.tmp"
            test_file.write_text("ok", encoding="utf-8")
            test_file.unlink()
            dir_results[str(d.relative_to(PROJECT_ROOT))] = "WRITABLE"
        except Exception as e:
            dir_results[str(d.relative_to(PROJECT_ROOT))] = f"WRITE_FAILED: {e}"
            all_writable = False

    return {
        "status": "HEALTHY" if all_writable else "DEGRADED",
        "directories": dir_results
    }


def check_web_server(port: int = 8501) -> Dict[str, Any]:
    """Checks Streamlit server liveness endpoint."""
    web_result = {
        "status": "UNKNOWN",
        "url": f"http://localhost:{port}/_stcore/health",
        "http_code": None,
        "error": None
    }
    try:
        req = urllib.request.Request(web_result["url"], headers={"User-Agent": "SmartInventoryHealthCheck/1.0"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            web_result["http_code"] = resp.getcode()
            body = resp.read().decode("utf-8", errors="ignore").strip()
            if resp.getcode() == 200:
                web_result["status"] = "HEALTHY"
                web_result["response"] = body
            else:
                web_result["status"] = "DEGRADED"
    except Exception as e:
        web_result["status"] = "OFFLINE"
        web_result["error"] = str(e)

    return web_result


def run_health_check(check_web: bool = False, web_port: int = 8501) -> Dict[str, Any]:
    """Runs all health check diagnostics and returns structured status dictionary."""
    db_res = check_database()
    ml_res = check_model_registry()
    dir_res = check_directories()

    overall = "HEALTHY"
    if db_res["status"] != "HEALTHY":
        if db_res.get("fallback_data", {}).get("available", False):
            overall = "DEGRADED"
        else:
            overall = "UNHEALTHY"

    if ml_res["status"] != "HEALTHY":
        if overall == "HEALTHY":
            overall = "DEGRADED"

    if dir_res["status"] != "HEALTHY":
        if overall == "HEALTHY":
            overall = "DEGRADED"

    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "overall_status": overall,
        "database": db_res,
        "model_registry": ml_res,
        "storage": dir_res
    }

    if check_web:
        web_res = check_web_server(port=web_port)
        report["web_server"] = web_res
        if web_res["status"] != "HEALTHY" and overall == "HEALTHY":
            report["overall_status"] = "DEGRADED"

    return report


def main():
    parser = argparse.ArgumentParser(description="SmartInventoryDemandPrediction Production Health Check")
    parser.add_argument("--smoke", action="store_true", help="Smoke test mode: exits 0 if HEALTHY or DEGRADED, 1 if UNHEALTHY")
    parser.add_argument("--strict", action="store_true", help="Strict mode: exits 1 if primary database is not HEALTHY")
    parser.add_argument("--json", action="store_true", help="Print report in JSON format")
    parser.add_argument("--check-web", action="store_true", help="Check Streamlit web server on port")
    parser.add_argument("--web-port", type=int, default=8501, help="Streamlit port to check (default 8501)")

    args = parser.parse_args()
    report = run_health_check(check_web=args.check_web, web_port=args.web_port)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("=" * 70)
        print(" SmartInventoryDemandPrediction - Production Health Diagnostic Report")
        print("=" * 70)
        print(f" Timestamp:      {report['timestamp']}")
        print(f" Overall Status: [{report['overall_status']}]")
        print("-" * 70)

        # Database
        db = report["database"]
        print(f"[Database] Status: {db['status']}")
        if db["latency_ms"] is not None:
            print(f"  Latency:       {db['latency_ms']} ms")
            print(f"  Version:       {db['details'].get('server_version', 'N/A')}")
            print(f"  Size:          {db['details'].get('database_size', 'N/A')}")
            print("  Core Tables:")
            for tbl, cnt in db.get("tables", {}).items():
                print(f"    - {tbl:<18}: {cnt} rows")
        elif db.get("fallback_data", {}).get("available"):
            print(f"  Fallback CSVs: AVAILABLE ({db['fallback_data']['csv_count']} files at {db['fallback_data']['path']})")
        if db.get("error"):
            print(f"  Error:         {db['error']}")

        print("-" * 70)
        # Model Registry
        ml = report["model_registry"]
        print(f"[Model Registry] Status: {ml['status']}")
        if ml["active_model_version"]:
            print(f"  Active Model:  {ml.get('model_name', 'Unknown')} ({ml['active_model_version']})")
            print(f"  Artifact File: {ml.get('artifact_file')}")
            print(f"  SHA-256 Hash:  {ml.get('sha256')}")
            print(f"  Inference:     {'READY' if ml.get('inference_ready') else 'NOT READY'}")
            metrics = ml.get("metrics", {})
            if metrics:
                mae_val = metrics.get("mae") or metrics.get("test_uncensored_mae")
                wape_val = metrics.get("wape") or metrics.get("test_uncensored_wape")
                rmse_val = metrics.get("rmse") or metrics.get("test_uncensored_rmse")
                wape_str = f"{round(wape_val * 100, 2)}%" if isinstance(wape_val, float) else "N/A"
                print(f"  Test Metrics:  MAE={mae_val}, WAPE={wape_str}, RMSE={rmse_val}")
        if ml.get("error"):
            print(f"  Error:         {ml['error']}")

        print("-" * 70)
        # Storage
        st = report["storage"]
        print(f"[Storage Directories] Status: {st['status']}")
        for path, status in st.get("directories", {}).items():
            print(f"  - {path:<28}: {status}")

        if "web_server" in report:
            print("-" * 70)
            web = report["web_server"]
            print(f"[Web Server] Status: {web['status']} ({web['url']})")
            if web.get("error"):
                print(f"  Notice:        {web['error']}")

        print("=" * 70)

    # Determine exit code
    if args.strict:
        if report["database"]["status"] != "HEALTHY" or report["model_registry"]["status"] != "HEALTHY":
            sys.exit(1)
        sys.exit(0)

    if args.smoke:
        if report["overall_status"] == "UNHEALTHY":
            sys.exit(1)
        sys.exit(0)

    # Default non-smoke exit
    if report["overall_status"] == "UNHEALTHY":
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
