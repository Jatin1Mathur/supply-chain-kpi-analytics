"""LOAD: write the star schema into PostgreSQL (full refresh) and create KPI views."""

from __future__ import annotations

import csv
import io
import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import Engine, create_engine, text

from .config import SQL_DIR

log = logging.getLogger(__name__)

# Dimensions first, fact last, so foreign keys always find their parent rows.
LOAD_ORDER = ["dim_date", "dim_customer", "dim_product", "dim_geography",
              "dim_shipping_mode", "fact_order_line"]


def get_engine(url: str) -> Engine:
    return create_engine(url, future=True)


def run_sql_file(engine: Engine, path: Path) -> None:
    """Run a whole .sql file. A raw DB-API cursor is used so '%' signs in the SQL
    are not treated as parameter placeholders."""
    sql = Path(path).read_text(encoding="utf-8")
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cur:
            cur.execute(sql)
        raw.commit()
    finally:
        raw.close()
    log.info("Executed %s", Path(path).name)


def _copy_insert(table, conn, keys, data_iter) -> None:
    """pandas.to_sql insert method that uses PostgreSQL COPY: about 10x faster
    than row-by-row INSERTs for the ~180k-row fact table."""
    buf = io.StringIO()
    csv.writer(buf).writerows(data_iter)
    buf.seek(0)
    cols = ", ".join(f'"{k}"' for k in keys)
    with conn.connection.cursor() as cur:
        cur.copy_expert(f"COPY {table.name} ({cols}) FROM STDIN WITH (FORMAT csv)", buf)


def load_star(engine: Engine, tables: dict[str, pd.DataFrame]) -> None:
    """Recreate the schema, insert all tables in one transaction, then build views.
    One transaction means a failed load never leaves half-filled tables behind."""
    run_sql_file(engine, SQL_DIR / "01_schema.sql")
    with engine.begin() as conn:
        for name in LOAD_ORDER:
            method = _copy_insert if engine.dialect.name == "postgresql" else "multi"
            tables[name].to_sql(name, conn, if_exists="append", index=False,
                                method=method, chunksize=50_000)
            log.info("Loaded %-18s %9s rows", name, f"{len(tables[name]):,}")
    run_sql_file(engine, SQL_DIR / "02_kpi_views.sql")
    with engine.connect() as conn:
        n = conn.execute(text("SELECT COUNT(*) FROM fact_order_line")).scalar_one()
    if n != len(tables["fact_order_line"]):
        raise RuntimeError(f"Row count check failed: expected {len(tables['fact_order_line'])}, found {n}")
    log.info("Row count check passed (%s fact rows in database)", f"{n:,}")


def export_csv(tables: dict[str, pd.DataFrame], out_dir: Path) -> None:
    """Optional: write the star schema as CSV files (fallback source for Power BI)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False)
    log.info("Exported %s tables as CSV to %s", len(tables), out_dir)
