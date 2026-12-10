"""Generate a SYNTHETIC file in the exact DataCo column layout.

Use it for tests and to try the pipeline before downloading the real dataset.
Numbers produced from it are made up: never report them as findings.
With dirty=True a few broken rows are added on purpose (a duplicate,
a negative shipping time, an unreadable date) so the validation step has
something to catch.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .config import SAMPLE_CSV

MODES = {"Standard Class": 4, "Second Class": 2, "First Class": 1, "Same Day": 0}
MARKETS = {
    "Europe": ["Western Europe", "Northern Europe", "Southern Europe", "Eastern Europe"],
    "LATAM": ["Central America", "South America", "Caribbean"],
    "Pacific Asia": ["Southeast Asia", "South Asia", "Oceania", "Eastern Asia"],
    "USCA": ["US Center", "East of USA", "West of USA", "South of  USA", "Canada"],
    "Africa": ["West Africa", "North Africa", "East Africa"],
}
PRODUCTS = [
    (1001, "Field & Stream Gun Safe", 45, "Fishing", "Fan Shop", 399.98),
    (1002, "Perfect Fitness Rip Deck", 17, "Cleats", "Apparel", 59.99),
    (1003, "Nike Men's Dri-FIT Polo", 24, "Women's Apparel", "Golf", 50.00),
    (1004, "O'Brien Men's Neoprene Vest", 18, "Men's Footwear", "Apparel", 49.98),
    (1005, "Diamondback Women's Bike", 46, "Indoor/Outdoor Games", "Fan Shop", 299.98),
    (1006, "Pelican Kayak", 48, "Water Sports", "Fan Shop", 199.99),
]


def make_sample(n: int = 5_000, seed: int = 42, dirty: bool = True) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    mode = rng.choice(list(MODES), size=n, p=[0.60, 0.20, 0.15, 0.05])
    scheduled = np.array([MODES[m] for m in mode])
    real = np.clip(scheduled + rng.integers(-1, 3, size=n), 0, 6)
    status = np.where(real > scheduled, "Late delivery",
                      np.where(real < scheduled, "Advance shipping", "Shipping on time"))
    canceled = rng.random(n) < 0.04
    status = np.where(canceled, "Shipping canceled", status)

    market = rng.choice(list(MARKETS), size=n)
    region = [rng.choice(MARKETS[m]) for m in market]
    prod_idx = rng.integers(0, len(PRODUCTS), size=n)
    qty = rng.integers(1, 6, size=n)
    price = np.array([PRODUCTS[i][5] for i in prod_idx])
    sales = np.round(price * qty, 2)
    discount = np.round(sales * rng.choice([0, 0.05, 0.1, 0.15, 0.25], size=n), 2)
    net = np.round(sales - discount, 2)
    profit = np.round(net * rng.normal(0.12, 0.25, size=n), 2)

    order_dt = pd.Timestamp("2017-01-01") + pd.to_timedelta(rng.integers(0, 365 * 24 * 60, size=n), unit="min")
    ship_dt = order_dt + pd.to_timedelta(real, unit="D")
    order_id = np.sort(rng.integers(10_000, 10_000 + max(n // 2, 1), size=n))

    df = pd.DataFrame({
        "Type": rng.choice(["DEBIT", "TRANSFER", "PAYMENT", "CASH"], size=n),
        "Days for shipping (real)": real,
        "Days for shipment (scheduled)": scheduled,
        "Benefit per order": profit,
        "Sales per customer": net,
        "Delivery Status": status,
        "Late_delivery_risk": (real > scheduled).astype(int),
        "Category Id": [PRODUCTS[i][2] for i in prod_idx],
        "Category Name": [PRODUCTS[i][3] for i in prod_idx],
        "Customer City": rng.choice(["Caguas", "Chicago", "Los Angeles", "Brooklyn"], size=n),
        "Customer Country": rng.choice(["Puerto Rico", "EE. UU."], size=n),
        "Customer Email": "XXXXXXXXX",
        "Customer Fname": "Synthetic",
        "Customer Id": rng.integers(1, 800, size=n),
        "Customer Lname": "Customer",
        "Customer Password": "XXXXXXXXX",
        "Customer Segment": rng.choice(["Consumer", "Corporate", "Home Office"], size=n, p=[0.52, 0.30, 0.18]),
        "Customer State": rng.choice(["PR", "IL", "CA", "NY"], size=n),
        "Customer Street": "Synthetic Street 1",
        "Department Name": [PRODUCTS[i][4] for i in prod_idx],
        "Market": market,
        "Order City": rng.choice(["Berlin", "Paris", "Madrid", "Sydney", "Mexico City"], size=n),
        "Order Country": rng.choice(["Alemania", "Francia", "España", "Australia", "México"], size=n),
        "Order Id": order_id,
        "Order Item Id": np.arange(1, n + 1),
        "Order Item Quantity": qty,
        "Order Item Discount": discount,
        "Sales": sales,
        "Order Item Total": net,
        "Order Profit Per Order": profit,
        "Order Region": region,
        "Order State": rng.choice(["Berlin", "Ile-de-France", "Madrid", "NSW"], size=n),
        "Order Status": np.where(canceled, "CANCELED", rng.choice(["COMPLETE", "PENDING", "PROCESSING", "CLOSED"], size=n)),
        "Product Card Id": [PRODUCTS[i][0] for i in prod_idx],
        "Product Name": [PRODUCTS[i][1] for i in prod_idx],
        "Product Price": price,
        "Product Description": "",
        "Shipping Mode": mode,
        "order date (DateOrders)": [f"{d.month}/{d.day}/{d.year} {d.hour}:{d.minute:02d}" for d in order_dt],
        "shipping date (DateOrders)": [f"{d.month}/{d.day}/{d.year} {d.hour}:{d.minute:02d}" for d in ship_dt],
    })

    if dirty:
        dup = df.iloc[[0]].copy()                       # exact duplicate order line
        bad_days = df.iloc[[1]].copy()
        bad_days["Order Item Id"] = n + 1
        bad_days["Days for shipping (real)"] = -2       # impossible value
        bad_date = df.iloc[[2]].copy()
        bad_date["Order Item Id"] = n + 2
        bad_date["order date (DateOrders)"] = "not a date"
        df = pd.concat([df, dup, bad_days, bad_date], ignore_index=True)
    return df


def main() -> None:
    p = argparse.ArgumentParser(description="Write a synthetic DataCo-format sample CSV")
    p.add_argument("--rows", type=int, default=5_000)
    p.add_argument("--out", type=Path, default=SAMPLE_CSV)
    p.add_argument("--clean", action="store_true", help="do not add broken rows")
    args = p.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    make_sample(args.rows, dirty=not args.clean).to_csv(args.out, index=False, encoding="latin-1")
    print(f"Wrote {args.out} (synthetic data, for testing only)")


if __name__ == "__main__":
    main()
