"""
Automated Unit and Integration Tests for Phase 12:
Deployment, Containerization, Health Check, and Production Verification.
"""

import os
import sys
import yaml
from pathlib import Path
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.health_check import (
    run_health_check,
    check_model_registry,
    check_directories,
    compute_file_sha256
)


def test_dockerfile_configuration():
    """Validates Dockerfile presence, multi-stage structure, and production hardening."""
    dockerfile_path = PROJECT_ROOT / "Dockerfile"
    assert dockerfile_path.exists(), "Dockerfile must exist in project root."

    content = dockerfile_path.read_text(encoding="utf-8")

    # Multi-stage build
    assert "AS builder" in content, "Dockerfile should use multi-stage build with builder stage."
    assert "AS runner" in content, "Dockerfile should use multi-stage build with runner stage."

    # Non-root unprivileged security hardening
    assert "useradd" in content or "adduser" in content, "Dockerfile must create a dedicated non-root user."
    assert "USER appuser" in content, "Dockerfile must execute under non-root appuser."

    # Port and health checks
    assert "EXPOSE 8501" in content, "Dockerfile must expose port 8501 for Streamlit."
    assert "HEALTHCHECK" in content, "Dockerfile must specify container health check."
    assert "streamlit" in content and "frontend/app.py" in content, "Entrypoint must launch frontend/app.py."


def test_docker_compose_configuration():
    """Validates docker-compose.yml syntax, service topologies, volumes, and health dependencies."""
    compose_path = PROJECT_ROOT / "docker-compose.yml"
    assert compose_path.exists(), "docker-compose.yml must exist in project root."

    with open(compose_path, "r", encoding="utf-8") as f:
        compose_data = yaml.safe_load(f)

    services = compose_data.get("services", {})
    assert "db" in services, "docker-compose.yml must define 'db' service."
    assert "web" in services, "docker-compose.yml must define 'web' service."

    # Database service assertions
    db_service = services["db"]
    assert "postgres" in db_service.get("image", "").lower(), "db service must use PostgreSQL image."
    assert "healthcheck" in db_service, "db service must define a healthcheck."
    assert any("postgres_data" in str(v) for v in db_service.get("volumes", [])), "db service must mount postgres_data volume."

    # Web service assertions
    web_service = services["web"]
    assert "depends_on" in web_service, "web service must depend on db."
    assert web_service["depends_on"]["db"]["condition"] == "service_healthy", (
        "web service must wait for db to be healthy."
    )
    assert "8501:8501" in web_service.get("ports", []), "web service must publish port 8501."

    # Top-level volume definitions
    volumes = compose_data.get("volumes", {})
    assert "postgres_data" in volumes, "docker-compose.yml must declare named volume postgres_data."
    assert "app_artifacts" in volumes, "docker-compose.yml must declare named volume app_artifacts."


def test_dockerignore_configuration():
    """Validates .dockerignore file exclusions."""
    dockerignore_path = PROJECT_ROOT / ".dockerignore"
    assert dockerignore_path.exists(), ".dockerignore must exist in project root."

    content = dockerignore_path.read_text(encoding="utf-8")
    lines = [line.strip() for line in content.splitlines() if line.strip() and not line.startswith("#")]

    expected_exclusions = [".git/", ".venv/", "__pycache__/", ".pytest_cache/"]
    for expected in expected_exclusions:
        assert any(expected in l for l in lines), f".dockerignore must exclude {expected}"


def test_env_example_configuration():
    """Validates .env.example contains all required production configuration keys."""
    env_path = PROJECT_ROOT / ".env.example"
    assert env_path.exists(), ".env.example must exist in project root."

    content = env_path.read_text(encoding="utf-8")
    required_keys = [
        "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD",
        "DEV_DB_NAME", "SECRET_KEY", "SESSION_TIMEOUT_MINUTES",
        "CEDA_API_URL", "POS_MAX_BATCH_SIZE", "DATA_DIR"
    ]
    for key in required_keys:
        assert f"{key}=" in content, f".env.example must document '{key}'"


def test_health_check_storage_and_models():
    """Tests health check storage directories and Model Registry status inspection."""
    dir_report = check_directories()
    assert dir_report["status"] == "HEALTHY", "Storage directories must be healthy and writable."
    assert "artifacts" in str(dir_report["directories"]), "artifacts directory must be verified."

    ml_report = check_model_registry()
    assert ml_report["status"] == "HEALTHY", f"Model Registry must be healthy: {ml_report.get('error')}"
    assert ml_report["registry_file"] is True
    assert ml_report["active_model_version"] is not None
    assert ml_report["artifact_exists"] is True
    assert ml_report["sha256"] is not None
    assert ml_report["inference_ready"] is True


def test_run_health_check_execution():
    """Tests end-to-end execution of run_health_check diagnostic function."""
    report = run_health_check(check_web=False)

    assert "timestamp" in report
    assert report["overall_status"] in ["HEALTHY", "DEGRADED"]
    assert "database" in report
    assert "model_registry" in report
    assert "storage" in report
    assert report["model_registry"]["status"] == "HEALTHY"


def test_compute_file_sha256(tmp_path):
    """Tests SHA-256 hash calculation on temporary file."""
    import hashlib
    content = "SmartInventoryPhase12Verification"
    test_file = tmp_path / "hash_test.txt"
    test_file.write_text(content, encoding="utf-8")

    expected_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    calculated_hash = compute_file_sha256(test_file)
    assert calculated_hash == expected_hash
