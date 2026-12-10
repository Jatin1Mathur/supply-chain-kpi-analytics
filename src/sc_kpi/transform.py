"""TRANSFORM: clean types, remove duplicates, derive KPI flags, build a star schema."""

from __future__ import annotations

import logging

import pandas as pd

from .config import CANCELED_STATUS

log = logging.getLogger(__name__)

INT_COLS = [
    "order_item_id", "order_id", "customer_id", "product_id", "category_id",
    "days_shipping_real", "days_shipping_scheduled", "late_delivery_risk", "quantity",
]
FLOAT_COLS = ["product_price", "sales", "discount", "net_sales", "profit"]
TEXT_COLS = [
    "delivery_status", "shipping_mode", "order_status", "payment_type",
    "customer_segment", "customer_city", "customer_state", "customer_country",
    "product_name", "category_name", "department_name",
    "market", "order_region", "order_country", "order_state", "order_city",
]
DATE_FORMAT = "%m/%d/%Y %H:%M"  # e.g. 1/31/2018 22:56


def standardize(df: pd.DataFrame) -> pd.DataFrame:
    """Convert text columns to proper types. Bad values become NaN/NaT so that
    validation can count and reject them instead of crashing the pipeline."""
    out = df.copy()
    for col in TEXT_COLS:
        out[col] = out[col].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    for col in INT_COLS:
        out[col] = pd.to_numeric(out[col], errors="coerce").astype("Int64")
    for col in FLOAT_COLS:
        out[col] = pd.to_numeric(out[col], errors="coerce").astype("float64")
    for col in ("order_date", "ship_date"):
        out[col] = pd.to_datetime(out[col], format=DATE_FORMAT, errors="coerce")
    return out


def drop_duplicates(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    """order_item_id is the grain of the fact table, so it must be unique."""
    before = len(df)
    out = df.drop_duplicates(subset="order_item_id", keep="first")
    removed = before - len(out)
    if removed:
        log.warning("Removed %s duplicate order lines", removed)
    return out, removed


def add_kpi_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Derive the delivery KPI flags used by SQL views and Power BI.

    - is_canceled: cancelled shipments are excluded from delivery KPIs
    - is_late:     delivered later than scheduled (real days > scheduled days)
    - is_on_time:  delivered on or before schedule
    - lead_time_gap_days: real minus scheduled shipping days (+ = late)
    """
    out = df.copy()
    out["is_canceled"] = (out["delivery_status"] == CANCELED_STATUS).fillna(False).astype(bool)
    late = out["days_shipping_real"] > out["days_shipping_scheduled"]
    out["is_late"] = (late & ~out["is_canceled"]).fillna(False).astype(bool)
    out["is_on_time"] = (~late & ~out["is_canceled"]).fillna(False).astype(bool)
    out["lead_time_gap_days"] = (out["days_shipping_real"] - out["days_shipping_scheduled"]).astype("Int64")
    return out


def _date_key(s: pd.Series) -> pd.Series:
    return (s.dt.year * 10000 + s.dt.month * 100 + s.dt.day).astype("int64")


def build_dim_date(df: pd.DataFrame) -> pd.DataFrame:
    """One row per calendar day from the first order to the last shipment, with no gaps,
    so time-intelligence functions (MoM, YTD) in Power BI work correctly."""
    start = df["order_date"].min().normalize()
    end = df["ship_date"].max().normalize()
    days = pd.Series(pd.date_range(start, end, freq="D"))
    return pd.DataFrame({
        "date_key": _date_key(days),
        "full_date": days.dt.date,
        "year": days.dt.year,
        "quarter": days.dt.quarter,
        "month": days.dt.month,
        "month_name": days.dt.strftime("%b"),
        "month_start": days.dt.to_period("M").dt.start_time.dt.date,
        "iso_week": days.dt.isocalendar().week.astype(int).values,
        "day_of_week": days.dt.dayofweek + 1,  # 1 = Monday
        "day_name": days.dt.strftime("%a"),
        "is_weekend": days.dt.dayofweek >= 5,
    })


def build_star(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Split the flat table into dimensions + one fact table (Kimball star schema)."""
    dim_customer = (
        df[["customer_id", "customer_segment", "customer_city", "customer_state", "customer_country"]]
        .drop_duplicates("customer_id").rename(columns={
            "customer_segment": "segment", "customer_city": "city",
            "customer_state": "state", "customer_country": "country"})
        .sort_values("customer_id").reset_index(drop=True)
    )
    dim_product = (
        df[["product_id", "product_name", "category_id", "category_name", "department_name", "product_price"]]
        .drop_duplicates("product_id").sort_values("product_id").reset_index(drop=True)
    )

    geo_cols = ["market", "order_region", "order_country", "order_state", "order_city"]
    dim_geography = df[geo_cols].drop_duplicates().sort_values(geo_cols).reset_index(drop=True)
    dim_geography.insert(0, "geo_key", range(1, len(dim_geography) + 1))

    dim_shipping_mode = (
        df[["shipping_mode", "days_shipping_scheduled"]]
        .groupby("shipping_mode", as_index=False)["days_shipping_scheduled"].median()
        .rename(columns={"days_shipping_scheduled": "scheduled_days_standard"})
        .sort_values("scheduled_days_standard").reset_index(drop=True)
    )
    dim_shipping_mode.insert(0, "shipping_mode_key", range(1, len(dim_shipping_mode) + 1))

    fact = df.merge(dim_geography, on=geo_cols, how="left").merge(
        dim_shipping_mode[["shipping_mode_key", "shipping_mode"]], on="shipping_mode", how="left")
    fact_order_line = pd.DataFrame({
        "order_item_id": fact["order_item_id"],
        "order_id": fact["order_id"],
        "order_date_key": _date_key(fact["order_date"]),
        "ship_date_key": _date_key(fact["ship_date"]),
        "customer_id": fact["customer_id"],
        "product_id": fact["product_id"],
        "geo_key": fact["geo_key"],
        "shipping_mode_key": fact["shipping_mode_key"],
        "order_ts": fact["order_date"],
        "ship_ts": fact["ship_date"],
        "order_status": fact["order_status"],
        "delivery_status": fact["delivery_status"],
        "payment_type": fact["payment_type"],
        "quantity": fact["quantity"],
        "sales": fact["sales"].round(2),
        "discount": fact["discount"].round(2),
        "net_sales": fact["net_sales"].round(2),
        "profit": fact["profit"].round(2),
        "days_shipping_real": fact["days_shipping_real"],
        "days_shipping_scheduled": fact["days_shipping_scheduled"],
        "lead_time_gap_days": fact["lead_time_gap_days"],
        "is_late": fact["is_late"],
        "is_on_time": fact["is_on_time"],
        "is_canceled": fact["is_canceled"],
    }).sort_values("order_item_id").reset_index(drop=True)

    tables = {
        "dim_date": build_dim_date(df),
        "dim_customer": dim_customer,
        "dim_product": dim_product,
        "dim_geography": dim_geography,
        "dim_shipping_mode": dim_shipping_mode,
        "fact_order_line": fact_order_line,
    }
    for name, t in tables.items():
        log.info("Built %-18s %9s rows", name, f"{len(t):,}")
    return tables
