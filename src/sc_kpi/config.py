"""Central configuration. Values come from environment variables (or a .env file)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://sc_user:sc_pass@localhost:5432/supply_chain",
)

RAW_CSV = Path(os.getenv("RAW_CSV", PROJECT_ROOT / "data" / "raw" / "DataCoSupplyChainDataset.csv"))
SAMPLE_CSV = PROJECT_ROOT / "data" / "sample" / "DataCo_sample_synthetic.csv"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
QUARANTINE_DIR = PROJECT_ROOT / "data" / "quarantine"
REPORTS_DIR = PROJECT_ROOT / "reports"
SQL_DIR = PROJECT_ROOT / "sql"

# The pipeline stops if more than this share of rows fails a critical data-quality rule.
MAX_REJECT_RATE = float(os.getenv("MAX_REJECT_RATE", "0.01"))

# Value in the "Delivery Status" column that marks a cancelled shipment.
CANCELED_STATUS = "Shipping canceled"
