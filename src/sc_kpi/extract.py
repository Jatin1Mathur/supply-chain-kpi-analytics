"""EXTRACT: read the raw DataCo CSV and keep only the columns the analysis needs.

Selecting columns here also drops personal data (customer names, e-mail,
password hash, street) on the way in, so it never reaches the database
(data minimisation, GDPR Art. 5).
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

# original DataCo column name -> clean snake_case name
COLUMN_MAP: dict[str, str] = {
    "Order Item Id": "order_item_id",
    "Order Id": "order_id",
    "order date (DateOrders)": "order_date",
    "shipping date (DateOrders)": "ship_date",
    "Days for shipping (real)": "days_shipping_real",
    "Days for shipment (scheduled)": "days_shipping_scheduled",
    "Delivery Status": "delivery_status",
    "Late_delivery_risk": "late_delivery_risk",
    "Shipping Mode": "shipping_mode",
    "Order Status": "order_status",
    "Type": "payment_type",
    "Customer Id": "customer_id",
    "Customer Segment": "customer_segment",
    "Customer City": "customer_city",
    "Customer State": "customer_state",
    "Customer Country": "customer_country",
    "Product Card Id": "product_id",
    "Product Name": "product_name",
    "Product Price": "product_price",
    "Category Id": "category_id",
    "Category Name": "category_name",
    "Department Name": "department_name",
    "Market": "market",
    "Order Region": "order_region",
    "Order Country": "order_country",
    "Order State": "order_state",
    "Order City": "order_city",
    "Order Item Quantity": "quantity",
    "Sales": "sales",
    "Order Item Discount": "discount",
    "Order Item Total": "net_sales",
    "Order Profit Per Order": "profit",
}


class SchemaError(ValueError):
    """Raised when the input file is missing expected columns."""


def extract(path: str | Path) -> pd.DataFrame:
    """Read the raw CSV and return only the mapped columns, renamed to snake_case."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Download DataCoSupplyChainDataset.csv from Kaggle "
            "into data/raw/, or run `sc-kpi-sample` and use --csv with the sample."
        )
    # The Kaggle file is Latin-1 encoded; reading everything as text first lets
    # the transform step control every type conversion explicitly.
    df = pd.read_csv(path, encoding="latin-1", dtype=str, keep_default_na=True)
    missing = sorted(set(COLUMN_MAP) - set(df.columns))
    if missing:
        raise SchemaError(f"Input file is missing columns: {missing}")
    dropped = len(df.columns) - len(COLUMN_MAP)
    log.info("Extracted %s rows; kept %s columns, dropped %s (incl. personal data)",
             f"{len(df):,}", len(COLUMN_MAP), dropped)
    return df[list(COLUMN_MAP)].rename(columns=COLUMN_MAP)
