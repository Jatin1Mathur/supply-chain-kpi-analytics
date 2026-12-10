"""Unit tests for extract, transform and validate. No database needed."""

import pandas as pd
import pytest

from sc_kpi.extract import COLUMN_MAP, SchemaError, extract
from sc_kpi.sample import make_sample
from sc_kpi.transform import add_kpi_columns, build_star, drop_duplicates, standardize
from sc_kpi.validate import DataQualityError, validate


@pytest.fixture(scope="module")
def raw_csv(tmp_path_factory):
    path = tmp_path_factory.mktemp("data") / "sample.csv"
    make_sample(800, seed=7, dirty=True).to_csv(path, index=False, encoding="latin-1")
    return path


@pytest.fixture(scope="module")
def prepared(raw_csv):
    df, _ = drop_duplicates(standardize(extract(raw_csv)))
    clean, rejected, checks = validate(df, max_reject_rate=0.05)
    return add_kpi_columns(clean), rejected, checks


def test_extract_keeps_only_mapped_columns_and_drops_personal_data(raw_csv):
    df = extract(raw_csv)
    assert list(df.columns) == list(COLUMN_MAP.values())
    assert not {"Customer Email", "Customer Password", "Customer Street"} & set(df.columns)


def test_extract_fails_on_missing_columns(tmp_path):
    bad = tmp_path / "bad.csv"
    pd.DataFrame({"Order Id": [1]}).to_csv(bad, index=False)
    with pytest.raises(SchemaError):
        extract(bad)


def test_standardize_parses_dates_and_numbers():
    df = standardize(extract_frame({"order date (DateOrders)": "1/31/2018 22:56", "Order Item Quantity": "3"}))
    assert df.loc[0, "order_date"] == pd.Timestamp("2018-01-31 22:56")
    assert df.loc[0, "quantity"] == 3


def test_duplicates_are_removed(raw_csv):
    df, removed = drop_duplicates(standardize(extract(raw_csv)))
    assert removed == 1
    assert df["order_item_id"].is_unique


def test_broken_rows_are_rejected(prepared):
    _, rejected, checks = prepared
    by_name = {c.name: c.failed_rows for c in checks}
    assert by_name["invalid_dates"] == 1
    assert by_name["invalid_shipping_days"] == 1
    assert len(rejected) == 2


def test_pipeline_stops_when_too_many_rows_are_bad(raw_csv):
    df, _ = drop_duplicates(standardize(extract(raw_csv)))
    df.loc[df.index[:50], "quantity"] = 0
    with pytest.raises(DataQualityError):
        validate(df, max_reject_rate=0.01)


def test_kpi_flags_are_consistent(prepared):
    df, _, _ = prepared
    delivered = df[~df["is_canceled"]]
    # every delivered line is exactly one of: late, on time
    assert (delivered["is_late"] ^ delivered["is_on_time"]).all()
    # cancelled lines are neither late nor on time
    assert not df.loc[df["is_canceled"], ["is_late", "is_on_time"]].any().any()
    assert (delivered["is_late"] == (delivered["lead_time_gap_days"] > 0)).all()


def test_star_schema_keys(prepared):
    df, _, _ = prepared
    t = build_star(df)
    fact = t["fact_order_line"]
    assert fact["order_item_id"].is_unique
    assert len(fact) == len(df)
    for dim, key in [("dim_customer", "customer_id"), ("dim_product", "product_id"),
                     ("dim_geography", "geo_key"), ("dim_shipping_mode", "shipping_mode_key")]:
        assert t[dim][key].is_unique
        assert fact[key].isin(t[dim][key]).all(), f"orphan {key} in fact table"
    assert fact["order_date_key"].isin(t["dim_date"]["date_key"]).all()
    assert fact["ship_date_key"].isin(t["dim_date"]["date_key"]).all()
    # the date dimension has no gaps
    dates = pd.to_datetime(t["dim_date"]["full_date"])
    assert (dates.diff().dropna() == pd.Timedelta(days=1)).all()


def extract_frame(overrides: dict) -> pd.DataFrame:
    """Build a one-row frame in extracted (renamed) format from the sample generator."""
    raw = make_sample(1, dirty=False).astype(str)
    for k, v in overrides.items():
        raw[k] = v
    return raw[list(COLUMN_MAP)].rename(columns=COLUMN_MAP)
