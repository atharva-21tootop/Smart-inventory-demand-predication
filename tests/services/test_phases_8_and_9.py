"""
Automated Integration and Regression Tests for Phase 8 and Phase 9:
- Phase 8: CEDA Agmarknet Market Intelligence Client, Resilient Backoff, Rate-Limiting, DB Sync, Volatility Analysis, and Price Anomalies.
- Phase 9: POS & Sales Ingestion Engine, Idempotency, SHA-256 Deduplication, Inventory Deltas, Customer Returns, and Sales Reconciliation.
"""

import os
import uuid
import pytest
from datetime import datetime, date
from backend.services.ceda_client import CEDAClient, CEDAAPIError
from backend.services.market_intelligence_service import MarketIntelligenceService
from backend.services.pos_ingestion_service import POSIngestionService
from database.db_connection import get_connection


@pytest.fixture
def test_dbname():
    # Use TEST_DB_NAME if in disposable test session, else None (defaults to configured DB)
    return os.getenv("TEST_DB_NAME") or os.getenv("DB_NAME", "smart_inventory_test")


# =============================================================================
# PHASE 8: MARKET INTELLIGENCE & CEDA TESTS
# =============================================================================

def test_ceda_client_normalization():
    """Verifies CEDA Agmarknet client normalizes raw payloads and generates SHA-256 hashes."""
    client = CEDAClient()
    raw_response = {
        "records": [
            {
                "commodity": "wheat",
                "state": "maharashtra",
                "district": "nashik",
                "market": "lasalgaon",
                "market_date": "2025-12-15",
                "min_price": "2100",
                "max_price": "2350",
                "modal_price": "2250",
                "arrival_quantity": "120.5",
            }
        ]
    }
    normalized = client._normalize_response(raw_response)
    assert len(normalized) == 1
    rec = normalized[0]
    assert rec["commodity"] == "Wheat"
    assert rec["state"] == "Maharashtra"
    assert rec["min_price"] == 2100.0
    assert rec["max_price"] == 2350.0
    assert rec["modal_price"] == 2250.0
    assert rec["arrival_quantity"] == 120.5
    assert len(rec["raw_payload_hash"]) == 64


def test_ceda_client_offline_fallback():
    """Verifies CEDA client gracefully falls back to deterministic baseline data when endpoint is unreachable."""
    client = CEDAClient(base_url="http://invalid-unreachable-domain-12345.com", timeout=0.5, max_retries=1)
    records = client.fetch_market_prices(commodity="Wheat", limit=10)
    assert len(records) > 0
    assert records[0]["commodity"] == "Wheat"
    assert "modal_price" in records[0]


def test_market_intelligence_sync_and_idempotency(test_dbname):
    """Verifies database synchronization and duplicate prevention in market_prices."""
    svc = MarketIntelligenceService(dbname=test_dbname)
    res1 = svc.sync_market_data(limit=20)
    assert res1["status"] == "SUCCESS"
    assert res1["records_retrieved"] > 0

    # Second sync with same data should not insert duplicate rows
    res2 = svc.sync_market_data(limit=20)
    assert res2["status"] == "SUCCESS"
    assert res2["records_inserted"] == 0  # 0 new rows inserted due to ON CONFLICT


def test_market_volatility_and_freshness(test_dbname):
    """Verifies computation of coefficient of variation (CV) and data freshness metadata."""
    svc = MarketIntelligenceService(dbname=test_dbname)
    freshness = svc.get_data_freshness_status()
    assert freshness["is_operational"] is True
    assert freshness["total_market_records"] > 0

    vol = svc.get_price_volatility_metrics()
    assert len(vol) > 0
    for v in vol:
        assert "coefficient_of_variation" in v
        assert v["coefficient_of_variation"] >= 0.0
        assert v["volatility_rating"] in ("High", "Moderate", "Low")


# =============================================================================
# PHASE 9: POS & SALES INGESTION TESTS
# =============================================================================

def test_pos_ingestion_sales_and_stock_reduction(test_dbname):
    """Verifies that a POS sale decrements closing stock, inserts sales, and logs inventory movements."""
    svc = POSIngestionService(dbname=test_dbname)
    unique_run = uuid.uuid4().hex[:6]
    tx_id = f"TX_S_{unique_run}"
    source = f"TERM_{unique_run}"
    
    # Get initial stock for PROD_001
    conn = get_connection(dbname=test_dbname)
    with conn.cursor() as cur:
        cur.execute("SELECT closing_stock FROM inventory WHERE product_id = 'PROD_001' ORDER BY date DESC LIMIT 1;")
        initial_stock = cur.fetchone()[0]
    conn.close()

    csv_data = f"""transaction_id,type,sku,quantity,unit_price,discount,tax,timestamp
{tx_id},SALE,ELEC-WH-1000,3,150.00,0.00,0.00,2025-12-31T14:00:00
"""
    res = svc.ingest_csv(csv_data, source_system=source)
    assert res["status"] == "COMPLETED"
    assert res["sales_count"] == 1
    assert res["inventory_deltas"]["PROD_001"] == -3

    # Verify inventory was decremented by exactly 3
    conn = get_connection(dbname=test_dbname)
    with conn.cursor() as cur:
        cur.execute("SELECT closing_stock FROM inventory WHERE product_id = 'PROD_001' ORDER BY date DESC LIMIT 1;")
        new_stock = cur.fetchone()[0]
        # Verify inventory movement was logged
        cur.execute("SELECT movement_type, quantity, movement_reference_type FROM inventory_movements WHERE reference_id = %s;", (tx_id,))
        mov = cur.fetchone()
    conn.close()

    assert new_stock == initial_stock - 3
    assert mov is not None
    assert mov[0] == "OUT"
    assert mov[1] == 3
    assert mov[2] == "POS_SALE"


def test_pos_ingestion_strict_idempotency(test_dbname):
    """Verifies that re-ingesting identical POS transactions produces zero duplicated sales or inventory changes."""
    svc = POSIngestionService(dbname=test_dbname)
    unique_run = uuid.uuid4().hex[:6]
    tx_id = f"TX_IDEMP_{unique_run}"
    source = f"IDEMP_{unique_run}"

    csv_data = f"""transaction_id,type,sku,quantity,unit_price,discount,tax,timestamp
{tx_id},SALE,SMART-WATCH-PRO,2,250.00,0.00,0.00,2025-12-31T15:00:00
"""
    # First ingestion
    res1 = svc.ingest_csv(csv_data, source_system=source)
    assert res1["status"] == "COMPLETED"
    assert res1["sales_count"] == 1

    # Check stock after first ingestion
    conn = get_connection(dbname=test_dbname)
    with conn.cursor() as cur:
        cur.execute("SELECT closing_stock FROM inventory WHERE product_id = 'PROD_002' ORDER BY date DESC LIMIT 1;")
        stock_after_first = cur.fetchone()[0]
    conn.close()

    # Second ingestion of identical payload
    res2 = svc.ingest_csv(csv_data, source_system=source)
    assert res2["status"] == "ALREADY_PROCESSED"
    assert res2["duplicates_skipped"] == 1

    # Verify stock remained completely unchanged
    conn = get_connection(dbname=test_dbname)
    with conn.cursor() as cur:
        cur.execute("SELECT closing_stock FROM inventory WHERE product_id = 'PROD_002' ORDER BY date DESC LIMIT 1;")
        stock_after_second = cur.fetchone()[0]
    conn.close()

    assert stock_after_second == stock_after_first, "Zero double-counting invariant violated: stock changed on duplicate import!"


def test_pos_ingestion_customer_returns(test_dbname):
    """Verifies that customer returns replenish inventory stock and log INBOUND movements."""
    svc = POSIngestionService(dbname=test_dbname)
    unique_run = uuid.uuid4().hex[:6]
    tx_id = f"TX_RET_{unique_run}"
    source = f"RET_{unique_run}"

    conn = get_connection(dbname=test_dbname)
    with conn.cursor() as cur:
        cur.execute("SELECT closing_stock FROM inventory WHERE product_id = 'PROD_003' ORDER BY date DESC LIMIT 1;")
        stock_before = cur.fetchone()[0]
    conn.close()

    csv_data = f"""transaction_id,type,sku,quantity,unit_price,discount,tax,timestamp
{tx_id},RETURN,4K-ACTION-CAM,2,400.00,0.00,0.00,2025-12-31T16:00:00
"""
    res = svc.ingest_csv(csv_data, source_system=source)
    assert res["status"] == "COMPLETED"
    assert res["returns_count"] == 1
    assert res["inventory_deltas"]["PROD_003"] == 2

    conn = get_connection(dbname=test_dbname)
    with conn.cursor() as cur:
        cur.execute("SELECT closing_stock FROM inventory WHERE product_id = 'PROD_003' ORDER BY date DESC LIMIT 1;")
        stock_after = cur.fetchone()[0]
        cur.execute("SELECT movement_type, quantity, movement_reference_type FROM inventory_movements WHERE reference_id = %s;", (tx_id,))
        mov = cur.fetchone()
    conn.close()

    assert stock_after == stock_before + 2
    assert mov is not None
    assert mov[0] == "IN"
    assert mov[1] == 2
    assert mov[2] == "POS_RETURN"


def test_pos_ingestion_cancelled_transactions(test_dbname):
    """Verifies that cancelled / voided POS transactions do not modify stock or create movements."""
    svc = POSIngestionService(dbname=test_dbname)
    unique_run = uuid.uuid4().hex[:6]
    tx_id = f"TX_VOID_{unique_run}"
    source = f"VOID_{unique_run}"

    conn = get_connection(dbname=test_dbname)
    with conn.cursor() as cur:
        cur.execute("SELECT closing_stock FROM inventory WHERE product_id = 'PROD_004' ORDER BY date DESC LIMIT 1;")
        stock_before = cur.fetchone()[0]
    conn.close()

    csv_data = f"""transaction_id,type,sku,quantity,unit_price,discount,tax,timestamp
{tx_id},CANCELLED,NOISE-CANCEL-BUDS,5,200.00,0.00,0.00,2025-12-31T17:00:00
"""
    res = svc.ingest_csv(csv_data, source_system=source)
    assert res["status"] == "COMPLETED"
    assert res["cancelled_count"] == 1
    assert "PROD_004" not in res["inventory_deltas"]

    conn = get_connection(dbname=test_dbname)
    with conn.cursor() as cur:
        cur.execute("SELECT closing_stock FROM inventory WHERE product_id = 'PROD_004' ORDER BY date DESC LIMIT 1;")
        stock_after = cur.fetchone()[0]
        cur.execute("SELECT 1 FROM inventory_movements WHERE reference_id = %s;", (tx_id,))
        mov = cur.fetchone()
    conn.close()

    assert stock_after == stock_before
    assert mov is None, "Cancelled transaction should not generate inventory movements"


def test_pos_sales_reconciliation(test_dbname):
    """Verifies POS sales and returns reconcile with physical inventory movements."""
    svc = POSIngestionService(dbname=test_dbname)
    recon = svc.reconcile_sales()
    assert recon["is_perfectly_reconciled"] is True
    assert recon["sales_unit_discrepancy"] == 0
    assert recon["returns_unit_discrepancy"] == 0

