"""
Market Intelligence Service.
Coordinates CEDA Agmarknet client synchronization, database storage, volatility analysis,
district/market comparisons, and price anomaly detection.
"""

import os
import time
import json
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, date
from pathlib import Path
import pandas as pd
import numpy as np

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except Exception:
    HAS_MATPLOTLIB = False
    plt = None

from database.db_connection import get_connection
from backend.services.ceda_client import CEDAClient, CEDAAPIError

logger = logging.getLogger(__name__)


class MarketIntelligenceService:
    """Service for external agricultural commodity market tracking and intelligence."""

    def __init__(self, client: Optional[CEDAClient] = None, dbname: Optional[str] = None):
        self.client = client or CEDAClient()
        self.dbname = dbname

    def sync_market_data(
        self,
        commodity: Optional[str] = None,
        state: Optional[str] = None,
        limit: int = 150,
    ) -> Dict[str, Any]:
        """
        Synchronizes market records from the CEDA API client into PostgreSQL.
        Logs the fetch history and tracks newly inserted records.
        """
        start_time = time.time()
        records_retrieved = 0
        records_inserted = 0
        status = "SUCCESS"
        error_msg = None

        try:
            records = self.client.fetch_market_prices(commodity=commodity, state=state, limit=limit)
            records_retrieved = len(records)

            if records:
                conn = get_connection(dbname=self.dbname)
                try:
                    with conn.cursor() as cur:
                        for r in records:
                            cur.execute(
                                """
                                INSERT INTO market_prices 
                                    (commodity, state, district, market, market_date, 
                                     arrival_quantity, min_price, max_price, modal_price, raw_payload_hash)
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                                ON CONFLICT (commodity, market, market_date) 
                                DO UPDATE SET
                                    arrival_quantity = EXCLUDED.arrival_quantity,
                                    min_price = EXCLUDED.min_price,
                                    max_price = EXCLUDED.max_price,
                                    modal_price = EXCLUDED.modal_price,
                                    raw_payload_hash = EXCLUDED.raw_payload_hash
                                RETURNING (xmax = 0);
                                """,
                                (
                                    r["commodity"],
                                    r["state"],
                                    r["district"],
                                    r["market"],
                                    r["market_date"],
                                    r["arrival_quantity"],
                                    r["min_price"],
                                    r["max_price"],
                                    r["modal_price"],
                                    r["raw_payload_hash"],
                                ),
                            )
                            row = cur.fetchone()
                            if row and row[0]:  # xmax = 0 means true insert (not update)
                                records_inserted += 1
                        conn.commit()
                finally:
                    conn.close()

        except Exception as e:
            status = "FAILED"
            error_msg = str(e)
            logger.error("Market data synchronization failed: %s", e)

        exec_duration = time.time() - start_time

        # Log to market_sync_history
        try:
            conn = get_connection(dbname=self.dbname)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO market_sync_history 
                        (source_endpoint, status, records_retrieved, records_inserted, execution_time_seconds, error_message)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (self.client.base_url, status, records_retrieved, records_inserted, round(exec_duration, 3), error_msg),
                )
                conn.commit()
            conn.close()
        except Exception as log_ex:
            logger.warning("Failed to record market sync history: %s", log_ex)

        return {
            "status": status,
            "records_retrieved": records_retrieved,
            "records_inserted": records_inserted,
            "execution_time_seconds": round(exec_duration, 3),
            "error_message": error_msg,
            "endpoint": self.client.base_url,
        }

    def get_market_prices_df(
        self,
        commodity: Optional[str] = None,
        state: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> pd.DataFrame:
        """Loads market records as a pandas DataFrame."""
        conn = get_connection(dbname=self.dbname)
        try:
            query = "SELECT * FROM market_prices WHERE 1=1"
            params = []
            if commodity:
                query += " AND commodity = %s"
                params.append(commodity)
            if state:
                query += " AND state = %s"
                params.append(state)
            if start_date:
                query += " AND market_date >= %s"
                params.append(start_date)
            if end_date:
                query += " AND market_date <= %s"
                params.append(end_date)
            query += " ORDER BY market_date ASC, commodity ASC;"

            with conn.cursor() as cur:
                cur.execute(query, tuple(params))
                cols = [desc[0] for desc in cur.description]
                rows = cur.fetchall()
                df = pd.DataFrame(rows, columns=cols)
                if not df.empty:
                    df["market_date"] = pd.to_datetime(df["market_date"])
                    for col in ["arrival_quantity", "min_price", "max_price", "modal_price"]:
                        df[col] = pd.to_numeric(df[col], errors="coerce")
                return df
        finally:
            conn.close()

    def get_price_volatility_metrics(self, commodity: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Calculates price volatility indicators for tracked commodities:
        Mean Modal Price, Std Dev, Coefficient of Variation (CV), Min/Max Spread.
        """
        df = self.get_market_prices_df(commodity=commodity)
        if df.empty:
            return []

        metrics = []
        for comm, grp in df.groupby("commodity"):
            prices = grp["modal_price"].dropna()
            if len(prices) == 0:
                continue
            mean_p = float(prices.mean())
            std_p = float(prices.std()) if len(prices) > 1 else 0.0
            cv = (std_p / mean_p) if mean_p > 0 else 0.0
            min_p = float(prices.min())
            max_p = float(prices.max())
            spread = max_p - min_p
            spread_pct = (spread / mean_p * 100.0) if mean_p > 0 else 0.0

            metrics.append({
                "commodity": comm,
                "observation_count": len(prices),
                "mean_modal_price": round(mean_p, 2),
                "std_modal_price": round(std_p, 2),
                "coefficient_of_variation": round(cv, 4),
                "min_price": round(min_p, 2),
                "max_price": round(max_p, 2),
                "price_spread": round(spread, 2),
                "price_spread_pct": round(spread_pct, 2),
                "volatility_rating": "High" if cv > 0.15 else ("Moderate" if cv > 0.08 else "Low"),
            })

        return sorted(metrics, key=lambda x: x["coefficient_of_variation"], reverse=True)

    def detect_unusual_price_movements(self, threshold_z: float = 2.0) -> List[Dict[str, Any]]:
        """
        Detects anomalous market price movements using rolling statistical z-score.
        Identifies sharp price surges or collapses (|z| > threshold_z).
        """
        df = self.get_market_prices_df()
        if df.empty:
            return []

        anomalies = []
        for (comm, mkt), grp in df.groupby(["commodity", "market"]):
            grp = grp.sort_values("market_date")
            if len(grp) < 5:
                continue

            mean = grp["modal_price"].mean()
            std = grp["modal_price"].std()
            if std == 0 or np.isnan(std):
                continue

            grp["z_score"] = (grp["modal_price"] - mean) / std
            outliers = grp[grp["z_score"].abs() >= threshold_z]

            for _, row in outliers.iterrows():
                z = float(row["z_score"])
                anomalies.append({
                    "commodity": comm,
                    "market": mkt,
                    "state": row["state"],
                    "district": row["district"],
                    "market_date": str(row["market_date"].date()),
                    "modal_price": float(row["modal_price"]),
                    "market_mean_price": round(float(mean), 2),
                    "z_score": round(z, 2),
                    "movement_type": "SURGE" if z > 0 else "PLUNGE",
                    "deviation_pct": round(((float(row["modal_price"]) - mean) / mean) * 100.0, 2),
                })

        return anomalies

    def get_data_freshness_status(self) -> Dict[str, Any]:
        """Returns the operational status, last sync timestamp, and total records count."""
        conn = get_connection(dbname=self.dbname)
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*), MIN(market_date), MAX(market_date) FROM market_prices;")
                row = cur.fetchone()
                total_records = row[0] if row else 0
                min_date = str(row[1]) if row and row[1] else None
                max_date = str(row[2]) if row and row[2] else None

                cur.execute(
                    "SELECT sync_timestamp, status, records_inserted, error_message "
                    "FROM market_sync_history ORDER BY sync_id DESC LIMIT 1;"
                )
                last_sync = cur.fetchone()
                last_sync_info = None
                if last_sync:
                    last_sync_info = {
                        "timestamp": last_sync[0].isoformat() if last_sync[0] else None,
                        "status": last_sync[1],
                        "records_inserted": last_sync[2],
                        "error_message": last_sync[3],
                    }

                return {
                    "total_market_records": total_records,
                    "earliest_market_date": min_date,
                    "latest_market_date": max_date,
                    "last_synchronization": last_sync_info,
                    "is_operational": True,
                }
        finally:
            conn.close()

    def generate_market_artifacts(self, output_dir: str = "artifacts") -> Dict[str, str]:
        """
        Computes market statistics, creates summary reports, and generates publication plots:
        - artifacts/reports/market_intelligence_summary.json
        - artifacts/plots/market_commodity_trends.png
        - artifacts/plots/market_price_volatility.png
        """
        reports_dir = Path(output_dir) / "reports"
        plots_dir = Path(output_dir) / "plots"
        reports_dir.mkdir(parents=True, exist_ok=True)
        plots_dir.mkdir(parents=True, exist_ok=True)

        # 1. Sync baseline data if empty
        freshness = self.get_data_freshness_status()
        if freshness["total_market_records"] == 0:
            self.sync_market_data(limit=150)
            freshness = self.get_data_freshness_status()

        volatility = self.get_price_volatility_metrics()
        anomalies = self.detect_unusual_price_movements()

        summary_data = {
            "freshness": freshness,
            "volatility_rankings": volatility,
            "detected_anomalies_count": len(anomalies),
            "anomalies_sample": anomalies[:10],
            "decoupling_notice": (
                "Agricultural wholesale commodity prices are maintained strictly for market intelligence "
                "and are logically decoupled from electronics retail sales demand forecasting."
            ),
        }

        summary_file = reports_dir / "market_intelligence_summary.json"
        summary_file.write_text(json.dumps(summary_data, indent=2), encoding="utf-8")

        # 2. Visualizations
        if HAS_MATPLOTLIB and plt is not None:
            df = self.get_market_prices_df()
            if not df.empty:
                # Plot 1: Commodity Price Trends
                plt.figure(figsize=(10, 5), dpi=300)
                top_commodities = df["commodity"].value_index if hasattr(df["commodity"], "value_index") else df["commodity"].unique()[:4]
                for comm in top_commodities:
                    comm_df = df[df["commodity"] == comm].groupby("market_date")["modal_price"].mean().reset_index()
                    plt.plot(comm_df["market_date"], comm_df["modal_price"], marker="o", markersize=3, label=comm, linewidth=2)
                plt.title("Wholesale Commodity Modal Price Trends (CEDA Agmarknet)", fontsize=13, fontweight="bold", pad=12)
                plt.xlabel("Market Date", fontsize=11)
                plt.ylabel("Modal Price (₹ / Quintal)", fontsize=11)
                plt.grid(True, linestyle="--", alpha=0.5)
                plt.legend(frameon=True)
                plt.tight_layout()
                trends_path = plots_dir / "market_commodity_trends.png"
                plt.savefig(trends_path)
                plt.close()

                # Plot 2: Volatility Comparison
                if volatility:
                    v_df = pd.DataFrame(volatility)
                    plt.figure(figsize=(9, 4.5), dpi=300)
                    bars = plt.bar(v_df["commodity"], v_df["coefficient_of_variation"] * 100.0, color="#2b5c8f", width=0.55)
                    plt.title("Commodity Price Volatility Index (Coefficient of Variation %)", fontsize=13, fontweight="bold", pad=12)
                    plt.xlabel("Commodity", fontsize=11)
                    plt.ylabel("Volatility (CV %)", fontsize=11)
                    plt.grid(axis="y", linestyle="--", alpha=0.5)
                    for bar in bars:
                        yval = bar.get_height()
                        plt.text(bar.get_x() + bar.get_width() / 2.0, yval + 0.2, f"{yval:.1f}%", ha="center", va="bottom", fontsize=9, fontweight="bold")
                    plt.tight_layout()
                    volatility_path = plots_dir / "market_price_volatility.png"
                    plt.savefig(volatility_path)
                    plt.close()

        return {
            "summary_file": str(summary_file),
            "trends_plot": str(plots_dir / "market_commodity_trends.png"),
            "volatility_plot": str(plots_dir / "market_price_volatility.png"),
        }
