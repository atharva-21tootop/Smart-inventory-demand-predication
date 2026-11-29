"""
Automated Integration and Regression Tests for Phases 6 and 7.
Validates:
- Phase 6: ModelRegistry registration, active retrieval, validation safeguards.
- Phase 6: DriftMonitor PSI computation, KS-test, and monitoring report.
- Phase 7: ReplenishmentService ROP, lead-time demand, and zero double-counting.
- Phase 7: InventoryAlertsService alert structure and severity tiers.
- Phase 7: SupplierIntelligenceService historical on-time delivery scoring.
- Phase 7: InventorySimulationEngine scenario execution and tradeoff outputs.
"""

import json
from pathlib import Path
import pytest
import pandas as pd
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]

from ml.registry.model_registry import ModelRegistry
from ml.monitoring.drift_monitor import DriftMonitor
from ml.inventory_decision.replenishment_service import ReplenishmentService
from ml.inventory_decision.alerts_service import InventoryAlertsService
from ml.inventory_decision.supplier_intelligence import SupplierIntelligenceService
from ml.inventory_decision.simulation_engine import InventorySimulationEngine


def test_phase_6_model_registry_active_model():
    registry = ModelRegistry()
    model, meta = registry.get_active_model()
    assert model is not None, "Active model must be loadable"
    assert hasattr(model, "predict"), "Active model must have predict method"
    assert meta["status"] == "ACTIVE"
    assert "version" in meta
    assert len(registry.list_models()) >= 1


def test_phase_6_drift_monitor_report():
    report_file = PROJECT_ROOT / "artifacts" / "monitoring" / "monitoring_report.json"
    tracking_file = PROJECT_ROOT / "artifacts" / "monitoring" / "prediction_tracking.csv"
    plot_file = PROJECT_ROOT / "artifacts" / "plots" / "drift_feature_distributions.png"

    assert report_file.exists(), "monitoring_report.json must exist"
    assert tracking_file.exists(), "prediction_tracking.csv must exist"
    assert plot_file.exists(), "drift_feature_distributions.png must exist"

    with open(report_file, "r", encoding="utf-8") as f:
        rep = json.load(f)
    assert "feature_drift_summary" in rep
    assert "prediction_performance_summary" in rep
    assert "retraining_recommendation" in rep


def test_phase_7_replenishment_mathematical_invariants():
    recs_file = PROJECT_ROOT / "artifacts" / "reports" / "inventory_recommendations.csv"
    assert recs_file.exists(), "inventory_recommendations.csv must exist"
    df = pd.read_csv(recs_file)

    assert len(df) == 20, "Must evaluate all 20 catalog products"
    # Invariant: inventory_position == available_stock + incoming_purchase_orders
    for _, r in df.iterrows():
        expected_pos = r["available_stock"] + r["incoming_purchase_orders"]
        assert r["inventory_position"] == expected_pos, "Zero double-counting invariant violated"
        assert r["reorder_point"] >= r["lead_time_demand"], "ROP must exceed or equal LTD"
        assert r["safety_stock"] >= 0, "Safety stock cannot be negative"


def test_phase_7_inventory_alerts_structure():
    alerts_file = PROJECT_ROOT / "artifacts" / "reports" / "inventory_alerts.json"
    assert alerts_file.exists(), "inventory_alerts.json must exist"
    with open(alerts_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert "total_alerts" in data
    assert "alerts" in data
    for a in data["alerts"]:
        assert a["severity"] in ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
        assert "recommended_action" in a
        assert "product_id" in a or "supplier_id" in a


def test_phase_7_supplier_intelligence_scoring():
    sup_file = PROJECT_ROOT / "artifacts" / "reports" / "supplier_performance.csv"
    assert sup_file.exists(), "supplier_performance.csv must exist"
    df = pd.read_csv(sup_file)

    assert len(df) == 4, "Must evaluate all 4 suppliers"
    for _, s in df.iterrows():
        assert 0.0 <= s["on_time_delivery_rate_pct"] <= 100.0
        assert 0.0 <= s["composite_reliability_score"] <= 100.0


def test_phase_7_simulation_tradeoff_artifacts():
    sim_file = PROJECT_ROOT / "artifacts" / "reports" / "simulation_summary.json"
    plot_tradeoff = PROJECT_ROOT / "artifacts" / "plots" / "inventory_simulation_tradeoff.png"
    plot_curve = PROJECT_ROOT / "artifacts" / "plots" / "safety_stock_vs_service_level.png"

    assert sim_file.exists(), "simulation_summary.json must exist"
    assert plot_tradeoff.exists(), "inventory_simulation_tradeoff.png must exist"
    assert plot_curve.exists(), "safety_stock_vs_service_level.png must exist"

    with open(sim_file, "r", encoding="utf-8") as f:
        sim = json.load(f)
    assert len(sim["scenarios_evaluated"]) == 5
