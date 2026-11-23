import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


# Project root:
# C:\Users\kshir\.gemini\antigravity\scratch\SmartInventoryDemandPrediction
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Load the .env file from the project root.
load_dotenv(PROJECT_ROOT / ".env")


def get_connection(dbname=None):
    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    db = dbname or os.getenv("DB_NAME", "smart_inventory")
    user = os.getenv("DB_USER", "postgres")
    password = os.getenv("DB_PASSWORD", "")

    if not password:
        raise RuntimeError(
            "DB_PASSWORD is not set. "
            "Please check the project's .env file."
        )

    return psycopg.connect(
        host=host,
        port=port,
        dbname=db,
        user=user,
        password=password,
        # Keep an unavailable local database from blocking Streamlit's first render.
        connect_timeout=int(os.getenv("DB_CONNECT_TIMEOUT", "3")),
    )
