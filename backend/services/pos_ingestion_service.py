"""
POS and Sales Ingestion Engine.
Provides an idempotent, transaction-safe ingestion layer for retail Point-of-Sale (POS) data:
- Flexible CSV and JSON batch ingestion
- Barcode / SKU alias resolution to canonical product_ids
- SHA-256 deduplication and transaction-level idempotency
- Strict separation of Sales, Customer Returns, and Cancelled transactions
- Deterministic deadlock-safe row locking (alphabetical product_id order)
- Dual-entry audit logging: sales table + immutable inventory_movements
- Live sales reconciliation and discrepancy detection
"""

import os
import io
import csv
import time
import json
import hashlib
import logging
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, date
from pathlib import Path
import pandas as pd

from database.db_connection import get_connection

logger = logging.getLogger(__name__)


# Default SKU Aliases / Barcodes mapping to canonical product_ids
DEFAULT_SKU_MAP = {
    "ELEC-WH-1000": "PROD_001",
    "BARCODE-PROD-001": "PROD_001",
    "SMART-WATCH-PRO": "PROD_002",
    "BARCODE-PROD-002": "PROD_002",
    "4K-ACTION-CAM": "PROD_003",
    "BARCODE-PROD-003": "PROD_003",
    "NOISE-CANCEL-BUDS": "PROD_004",
    "BARCODE-PROD-004": "PROD_004",
    "GAMING-MOUSE-RGB": "PROD_005",
    "BARCODE-PROD-005": "PROD_005",
}


class POSIngestionError(Exception):
    """Base exception for POS ingestion failures."""
    pass


class POSIngestionService:
    """Enterprise service for idempotent POS transaction ingestion and sales reconciliation."""

    def __init__(self, dbname: Optional[str] = None, sku_map: Optional[Dict[str, str]] = None):
        self.dbname = dbname
        self.sku_map = sku_map or DEFAULT_SKU_MAP.copy()

    def resolve_product_id(self, identifier: str) -> str:
        """Resolves SKU alias or barcode to canonical product_id."""
        clean_id = str(identifier).strip().upper()
        if clean_id.startswith("PROD_") and len(clean_id) <= 10:
            return clean_id
        if clean_id in self.sku_map:
            return self.sku_map[clean_id]
        return clean_id

    def ingest_csv(
        self,
        csv_content_or_path: Any,
        source_system: str = "POS_TERMINAL_CSV",
        operator: str = "SYSTEM",
    ) -> Dict[str, Any]:
        """
        Parses and ingests a POS transaction CSV batch.
        Accepts a file path, file-like object, or raw string.
        """
        if isinstance(csv_content_or_path, (str, Path)) and os.path.exists(str(csv_content_or_path)):
            with open(csv_content_or_path, "r", encoding="utf-8") as f:
                content = f.read()
        elif isinstance(csv_content_or_path, (io.StringIO, io.TextIOBase)):
            content = csv_content_or_path.read()
        else:
            content = str(csv_content_or_path)

        reader = csv.DictReader(io.StringIO(content))
        records = []
        for idx, row in enumerate(reader, start=1):
            records.append({
                "external_transaction_id": row.get("transaction_id") or row.get("external_id") or f"TX_{idx:05d}",
                "transaction_type": row.get("transaction_type", row.get("type", "SALE")).strip().upper(),
                "product_identifier": row.get("product_id") or row.get("sku") or row.get("barcode"),
                "quantity": int(row.get("quantity", 1)),
                "unit_price": float(row.get("unit_price", row.get("price", 0.0))),
                "discount": float(row.get("discount", 0.0)),
                "tax": float(row.get("tax", 0.0)),
                "customer_id": row.get("customer_id") or None,
                "transaction_timestamp": row.get("timestamp") or row.get("date") or datetime.now().isoformat(),
            })

        return self.ingest_batch(records=records, source_system=source_system, operator=operator, raw_payload=content)

    def ingest_batch(
        self,
        records: List[Dict[str, Any]],
        source_system: str = "POS_API",
        operator: str = "SYSTEM",
        raw_payload: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Executes idempotent, transaction-safe ingestion of POS transaction records.
        """
        start_time = time.time()
        if not records:
            return {
                "status": "EMPTY_BATCH",
                "batch_id": None,
                "total_processed": 0,
                "sales_count": 0,
                "returns_count": 0,
                "cancelled_count": 0,
                "duplicates_skipped": 0,
                "total_revenue": 0.0,
            }

        # 1. Compute deterministic batch hash
        payload_data = raw_payload or json.dumps(records, sort_keys=True)
        batch_id = hashlib.sha256(f"{source_system}_{payload_data}".encode("utf-8")).hexdigest()[:32]

        conn = get_connection(dbname=self.dbname)
        try:
            with conn.cursor() as cur:
                # Check if batch was already processed
                cur.execute("SELECT status, total_transactions, total_revenue FROM pos_batches WHERE batch_id = %s;", (batch_id,))
                existing_batch = cur.fetchone()
                if existing_batch and existing_batch[0] == "COMPLETED":
                    logger.info("POS batch %s already processed. Returning idempotent response.", batch_id)
                    return {
                        "status": "ALREADY_PROCESSED",
                        "batch_id": batch_id,
                        "total_processed": existing_batch[1],
                        "duplicates_skipped": existing_batch[1],
                        "total_revenue": float(existing_batch[2]),
                        "idempotency_note": "Batch previously executed. Zero duplicate sales or inventory changes applied.",
                    }

                # Register batch row
                cur.execute(
                    """
                    INSERT INTO pos_batches (batch_id, source_system, operator, status)
                    VALUES (%s, %s, %s, 'PROCESSING')
                    ON CONFLICT (batch_id) DO NOTHING;
                    """,
                    (batch_id, source_system, operator),
                )

                # Collect existing transaction IDs in this source_system to enforce idempotency
                ext_ids = [str(r["external_transaction_id"]).strip() for r in records]
                cur.execute(
                    "SELECT external_transaction_id FROM pos_transactions WHERE source_system = %s AND external_transaction_id = ANY(%s);",
                    (source_system, ext_ids),
                )
                already_ingested_ids = {row[0] for row in cur.fetchall()}

                # Sort records by product_id to ensure deterministic row-locking order and eliminate deadlocks
                valid_records = []
                duplicates_count = 0
                for r in records:
                    ext_id = str(r["external_transaction_id"]).strip()
                    if ext_id in already_ingested_ids:
                        duplicates_count += 1
                        continue
                    prod_id = self.resolve_product_id(r["product_identifier"])
                    valid_records.append({**r, "product_id": prod_id, "external_transaction_id": ext_id})

                valid_records.sort(key=lambda x: (x["product_id"], x["external_transaction_id"]))

                sales_count = 0
                returns_count = 0
                cancelled_count = 0
                total_revenue = 0.0
                inventory_deltas = {}

                for item in valid_records:
                    ext_id = item["external_transaction_id"]
                    tx_type = item["transaction_type"]
                    prod_id = item["product_id"]
                    qty = int(item["quantity"])
                    price = float(item["unit_price"])
                    discount = float(item.get("discount", 0.0))
                    tax = float(item.get("tax", 0.0))
                    cust_id = item.get("customer_id")
                    tx_timestamp = item["transaction_timestamp"]

                    # Parse timestamp date
                    if isinstance(tx_timestamp, str):
                        try:
                            tx_date = datetime.fromisoformat(tx_timestamp.replace("Z", "+00:00")).date()
                        except ValueError:
                            tx_date = datetime.strptime(tx_timestamp[:10], "%Y-%m-%d").date()
                    elif isinstance(tx_timestamp, datetime):
                        tx_date = tx_timestamp.date()
                    else:
                        tx_date = date.today()

                    net_amount = round((price * qty) - discount + tax, 2)
                    tx_hash = hashlib.sha256(f"{source_system}_{ext_id}_{prod_id}".encode("utf-8")).hexdigest()[:32]

                    # 1. Cancelled / Void transactions: Log in audit table only, no inventory or sales changes
                    if tx_type in ("CANCELLED", "VOID"):
                        cur.execute(
                            """
                            INSERT INTO pos_transactions 
                                (transaction_id, batch_id, source_system, external_transaction_id, 
                                 transaction_type, product_id, customer_id, quantity, unit_price, 
                                 discount, tax, net_amount, transaction_timestamp, status)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'CANCELLED');
                            """,
                            (tx_hash, batch_id, source_system, ext_id, tx_type, prod_id, cust_id, qty, price, discount, tax, net_amount, tx_timestamp),
                        )
                        cancelled_count += 1
                        continue

                    # 2. Lock inventory row for product on target date (or latest date)
                    cur.execute(
                        """
                        SELECT inventory_id, closing_stock, observed_units_sold, date 
                        FROM inventory 
                        WHERE product_id = %s AND date = %s 
                        FOR UPDATE;
                        """,
                        (prod_id, tx_date),
                    )
                    inv_row = cur.fetchone()

                    # Fallback to latest inventory date if specific date not found
                    if not inv_row:
                        cur.execute(
                            """
                            SELECT inventory_id, closing_stock, observed_units_sold, date 
                            FROM inventory 
                            WHERE product_id = %s 
                            ORDER BY date DESC LIMIT 1 
                            FOR UPDATE;
                            """,
                            (prod_id,),
                        )
                        inv_row = cur.fetchone()

                    if not inv_row:
                        raise POSIngestionError(f"No inventory record found in database for product {prod_id}")

                    inv_id, cur_stock, cur_sold, actual_date = inv_row

                    # Validate customer_id exists or set to None
                    if cust_id:
                        cur.execute("SELECT 1 FROM customers WHERE customer_id = %s;", (cust_id,))
                        if not cur.fetchone():
                            cust_id = None

                    # 3. Handle Sales Transaction
                    if tx_type == "SALE":
                        if cur_stock < qty:
                            logger.warning("Low stock warning: Product %s current stock %d < requested %d", prod_id, cur_stock, qty)

                        new_stock = max(0, cur_stock - qty)
                        new_sold = cur_sold + qty

                        # Update inventory
                        cur.execute(
                            "UPDATE inventory SET closing_stock = %s, observed_units_sold = %s WHERE inventory_id = %s;",
                            (new_stock, new_sold, inv_id),
                        )

                        # Compute discount rate fraction [0.0, 1.0] for sales table constraint
                        gross_val = price * qty
                        discount_rate = min(1.0, max(0.0, round(discount / gross_val, 4))) if gross_val > 0 else 0.0

                        # Insert into sales table
                        sale_id = f"POS_{source_system[:6]}_{ext_id}"[:50]
                        cur.execute(
                            """
                            INSERT INTO sales (sale_id, date, product_id, customer_id, quantity, unit_price, discount, revenue)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (sale_id) DO NOTHING;
                            """,
                            (sale_id, actual_date, prod_id, cust_id, qty, price, discount_rate, net_amount),
                        )

                        # Insert into inventory_movements (Outbound Movement)
                        mov_id = f"MOV_{sale_id}"[:50]
                        cur.execute(
                            """
                            INSERT INTO inventory_movements 
                                (movement_id, product_id, quantity, unit, movement_type, 
                                 movement_date, operator, reference_id, movement_reference_type)
                            VALUES (%s, %s, %s, 'UNITS', 'OUT', %s, %s, %s, 'POS_SALE')
                            ON CONFLICT (movement_id) DO NOTHING;
                            """,
                            (mov_id, prod_id, qty, actual_date, operator, ext_id),
                        )

                        sales_count += 1
                        total_revenue += net_amount
                        inventory_deltas[prod_id] = inventory_deltas.get(prod_id, 0) - qty

                    # 4. Handle Customer Return Transaction
                    elif tx_type == "RETURN":
                        new_stock = cur_stock + qty
                        # Update inventory
                        cur.execute(
                            "UPDATE inventory SET closing_stock = %s WHERE inventory_id = %s;",
                            (new_stock, inv_id),
                        )

                        # Insert negative movement into inventory_movements (Inbound Movement)
                        mov_id = f"MOV_RET_{source_system[:6]}_{ext_id}"[:50]
                        cur.execute(
                            """
                            INSERT INTO inventory_movements 
                                (movement_id, product_id, quantity, unit, movement_type, 
                                 movement_date, operator, reference_id, movement_reference_type)
                            VALUES (%s, %s, %s, 'UNITS', 'IN', %s, %s, %s, 'POS_RETURN')
                            ON CONFLICT (movement_id) DO NOTHING;
                            """,
                            (mov_id, prod_id, qty, actual_date, operator, ext_id),
                        )

                        returns_count += 1
                        total_revenue -= net_amount
                        inventory_deltas[prod_id] = inventory_deltas.get(prod_id, 0) + qty

                    # Log into pos_transactions table
                    cur.execute(
                        """
                        INSERT INTO pos_transactions 
                            (transaction_id, batch_id, source_system, external_transaction_id, 
                             transaction_type, product_id, customer_id, quantity, unit_price, 
                             discount, tax, net_amount, transaction_timestamp, status)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'PROCESSED');
                        """,
                        (tx_hash, batch_id, source_system, ext_id, tx_type, prod_id, cust_id, qty, price, discount, tax, net_amount, tx_timestamp),
                    )

                # Update batch row to COMPLETED
                cur.execute(
                    """
                    UPDATE pos_batches 
                    SET total_transactions = %s, sales_count = %s, returns_count = %s, 
                        cancelled_count = %s, total_revenue = %s, status = 'COMPLETED'
                    WHERE batch_id = %s;
                    """,
                    (len(records), sales_count, returns_count, cancelled_count, total_revenue, batch_id),
                )

                conn.commit()

        except Exception as e:
            conn.rollback()
            logger.error("POS transaction batch ingestion aborted: %s", e)
            raise e
        finally:
            conn.close()

        duration = time.time() - start_time
        return {
            "status": "COMPLETED",
            "batch_id": batch_id,
            "total_processed": len(records),
            "valid_processed": len(valid_records),
            "sales_count": sales_count,
            "returns_count": returns_count,
            "cancelled_count": cancelled_count,
            "duplicates_skipped": duplicates_count,
            "total_revenue": round(total_revenue, 2),
            "inventory_deltas": inventory_deltas,
            "execution_duration_seconds": round(duration, 3),
        }

    def reconcile_sales(self) -> Dict[str, Any]:
        """
        Cross-checks POS recorded sales against physical inventory_movements and sales table.
        Verifies zero double-counting and transaction alignment.
        """
        conn = get_connection(dbname=self.dbname)
        try:
            with conn.cursor() as cur:
                # 1. Total POS sales transactions
                cur.execute(
                    """
                    SELECT COUNT(*), COALESCE(SUM(quantity), 0), COALESCE(SUM(net_amount), 0.0) 
                    FROM pos_transactions WHERE transaction_type = 'SALE' AND status = 'PROCESSED';
                    """
                )
                pos_sales = cur.fetchone()

                # 2. Total POS returns
                cur.execute(
                    """
                    SELECT COUNT(*), COALESCE(SUM(quantity), 0), COALESCE(SUM(net_amount), 0.0) 
                    FROM pos_transactions WHERE transaction_type = 'RETURN' AND status = 'PROCESSED';
                    """
                )
                pos_returns = cur.fetchone()

                # 3. Total POS inventory movements (OUT vs IN)
                cur.execute(
                    """
                    SELECT movement_type, COUNT(*), COALESCE(SUM(quantity), 0)
                    FROM inventory_movements
                    WHERE movement_reference_type IN ('POS_SALE', 'POS_RETURN')
                    GROUP BY movement_type;
                    """
                )
                mov_data = {r[0]: {"count": r[1], "quantity": r[2]} for r in cur.fetchall()}

                pos_sale_qty = int(pos_sales[1]) if pos_sales else 0
                mov_out_qty = int(mov_data.get("OUT", {}).get("quantity", 0))

                pos_return_qty = int(pos_returns[1]) if pos_returns else 0
                mov_in_qty = int(mov_data.get("IN", {}).get("quantity", 0))

                discrepancy_sales = abs(pos_sale_qty - mov_out_qty)
                discrepancy_returns = abs(pos_return_qty - mov_in_qty)

                is_reconciled = (discrepancy_sales == 0) and (discrepancy_returns == 0)

                return {
                    "pos_total_sales_count": pos_sales[0] if pos_sales else 0,
                    "pos_total_sales_units": pos_sale_qty,
                    "pos_total_sales_revenue": float(pos_sales[2]) if pos_sales else 0.0,
                    "pos_total_returns_count": pos_returns[0] if pos_returns else 0,
                    "pos_total_returns_units": pos_return_qty,
                    "pos_total_returns_amount": float(pos_returns[2]) if pos_returns else 0.0,
                    "movement_outbound_units": mov_out_qty,
                    "movement_inbound_units": mov_in_qty,
                    "sales_unit_discrepancy": discrepancy_sales,
                    "returns_unit_discrepancy": discrepancy_returns,
                    "is_perfectly_reconciled": is_reconciled,
                    "reconciliation_timestamp": datetime.now().isoformat(),
                }
        finally:
            conn.close()

    def generate_pos_artifacts(self, output_dir: str = "artifacts") -> Dict[str, str]:
        """
        Generates and saves POS audit and reconciliation artifacts:
        - artifacts/reports/pos_reconciliation_summary.csv
        - artifacts/reports/pos_ingestion_audit.json
        """
        reports_dir = Path(output_dir) / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        recon = self.reconcile_sales()

        # Audit JSON
        audit_file = reports_dir / "pos_ingestion_audit.json"
        audit_file.write_text(json.dumps(recon, indent=2), encoding="utf-8")

        # Reconciliation CSV
        recon_df = pd.DataFrame([
            {"Metric": "POS Sales Count", "Value": recon["pos_total_sales_count"]},
            {"Metric": "POS Sales Units", "Value": recon["pos_total_sales_units"]},
            {"Metric": "POS Net Revenue (₹)", "Value": recon["pos_total_sales_revenue"]},
            {"Metric": "POS Returns Count", "Value": recon["pos_total_returns_count"]},
            {"Metric": "POS Returns Units", "Value": recon["pos_total_returns_units"]},
            {"Metric": "Inventory Movement Units Out", "Value": recon["movement_outbound_units"]},
            {"Metric": "Inventory Movement Units In", "Value": recon["movement_inbound_units"]},
            {"Metric": "Sales Discrepancy", "Value": recon["sales_unit_discrepancy"]},
            {"Metric": "Returns Discrepancy", "Value": recon["returns_unit_discrepancy"]},
            {"Metric": "Reconciled Status", "Value": "VERIFIED PERFECT" if recon["is_perfectly_reconciled"] else "DISCREPANCY DETECTED"},
        ])
        summary_csv = reports_dir / "pos_reconciliation_summary.csv"
        recon_df.to_csv(summary_csv, index=False)

        return {
            "audit_file": str(audit_file),
            "summary_csv": str(summary_csv),
        }
