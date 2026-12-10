"""VALIDATE: rule-based data-quality checks.

Critical rules  -> failing rows are rejected and written to data/quarantine/
                   (the pipeline stops if too many rows fail).
Warning rules   -> rows are kept, but the count is reported, because they
                   point to a business question rather than broken data.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import pandas as pd

log = logging.getLogger(__name__)

KNOWN_SHIPPING_MODES = {"Standard Class", "Second Class", "First Class", "Same Day"}
KNOWN_DELIVERY_STATUS = {"Advance shipping", "Late delivery", "Shipping on time", "Shipping canceled"}
KEY_COLS = ["order_item_id", "order_id", "customer_id", "product_id"]


class DataQualityError(RuntimeError):
    """Raised when too many rows fail critical checks."""


@dataclass
class CheckResult:
    name: str
    severity: str  # "critical" | "warning"
    failed_rows: int
    description: str


def _critical_rules(df: pd.DataFrame) -> dict[str, tuple[pd.Series, str]]:
    return {
        "missing_keys": (df[KEY_COLS].isna().any(axis=1),
                         "order line, order, customer or product id is empty"),
        "invalid_dates": (df["order_date"].isna() | df["ship_date"].isna(),
                          "order or shipping date could not be parsed"),
        "invalid_shipping_days": ((df["days_shipping_real"] < 0) | (df["days_shipping_scheduled"] < 0)
                                  | df["days_shipping_real"].isna() | df["days_shipping_scheduled"].isna(),
                                  "shipping days are missing or negative"),
        "non_positive_quantity": (df["quantity"].isna() | (df["quantity"] <= 0),
                                  "quantity is missing, zero or negative"),
        "missing_sales": (df["sales"].isna() | df["net_sales"].isna(),
                          "sales amount is missing"),
    }


def _warning_rules(df: pd.DataFrame) -> dict[str, tuple[pd.Series, str]]:
    late = df["days_shipping_real"] > df["days_shipping_scheduled"]
    return {
        "ship_before_order": (df["ship_date"] < df["order_date"],
                              "shipping date is earlier than order date"),
        "late_flag_mismatch": (late.astype("boolean") != (df["late_delivery_risk"] == 1).astype("boolean"),
                               "source Late_delivery_risk disagrees with real vs scheduled days"),
        "unknown_shipping_mode": (~df["shipping_mode"].isin(KNOWN_SHIPPING_MODES),
                                  "shipping mode not in the expected list"),
        "unknown_delivery_status": (~df["delivery_status"].isin(KNOWN_DELIVERY_STATUS),
                                    "delivery status not in the expected list"),
        "negative_profit": (df["profit"] < 0, "order line sold at a loss (business signal, not an error)"),
    }


def validate(df: pd.DataFrame, max_reject_rate: float = 0.01
             ) -> tuple[pd.DataFrame, pd.DataFrame, list[CheckResult]]:
    """Return (clean rows, rejected rows, check results)."""
    results: list[CheckResult] = []
    reject_mask = pd.Series(False, index=df.index)

    for name, (mask, desc) in _critical_rules(df).items():
        mask = mask.fillna(True).astype(bool)
        results.append(CheckResult(name, "critical", int(mask.sum()), desc))
        reject_mask |= mask

    for name, (mask, desc) in _warning_rules(df).items():
        mask = mask.fillna(False).astype(bool)
        results.append(CheckResult(name, "warning", int(mask.sum()), desc))

    rejected = df[reject_mask].copy()
    clean = df[~reject_mask].copy()
    rate = len(rejected) / max(len(df), 1)

    for r in results:
        if r.failed_rows:
            level = logging.WARNING if r.severity == "critical" else logging.INFO
            log.log(level, "[%s] %s: %s rows - %s", r.severity, r.name, f"{r.failed_rows:,}", r.description)
    log.info("Validation: %s rows kept, %s rejected (%.3f%%)", f"{len(clean):,}", f"{len(rejected):,}", rate * 100)

    if rate > max_reject_rate:
        raise DataQualityError(
            f"{rate:.2%} of rows failed critical checks (limit {max_reject_rate:.2%}). "
            "Inspect data/quarantine/rejected_rows.csv before loading.")
    return clean, rejected, results
