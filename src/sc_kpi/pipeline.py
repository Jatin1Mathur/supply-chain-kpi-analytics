"""Run the full ETL: extract -> standardize -> deduplicate -> validate -> derive KPIs
-> build star schema -> load into PostgreSQL (+ optional CSV export).

Usage:
    sc-kpi-etl                                   # real Kaggle file in data/raw/
    sc-kpi-etl --csv data/sample/DataCo_sample_synthetic.csv
    sc-kpi-etl --export-csv                      # also write CSVs for Power BI
    sc-kpi-etl --skip-db --export-csv            # no database, CSVs only
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

from . import config
from .extract import extract
from .load import export_csv, get_engine, load_star
from .transform import add_kpi_columns, build_star, drop_duplicates, standardize
from .validate import validate

log = logging.getLogger("sc_kpi")


def run(csv_path: Path, db_url: str | None, export: bool,
        max_reject_rate: float = config.MAX_REJECT_RATE) -> dict:
    t0 = time.perf_counter()
    raw = extract(csv_path)
    df = standardize(raw)
    df, n_dupes = drop_duplicates(df)
    clean, rejected, checks = validate(df, max_reject_rate=max_reject_rate)

    if len(rejected):
        config.QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
        rejected.to_csv(config.QUARANTINE_DIR / "rejected_rows.csv", index=False)
        log.warning("Wrote %s rejected rows to data/quarantine/rejected_rows.csv", len(rejected))

    tables = build_star(add_kpi_columns(clean))

    if db_url:
        load_star(get_engine(db_url), tables)
    if export:
        export_csv(tables, config.PROCESSED_DIR)

    summary = {
        "source_file": Path(csv_path).name,
        "rows_read": len(raw),
        "duplicates_removed": n_dupes,
        "rows_rejected": len(rejected),
        "rows_loaded": len(tables["fact_order_line"]),
        "checks": [c.__dict__ for c in checks],
        "seconds": round(time.perf_counter() - t0, 1),
    }
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (config.REPORTS_DIR / "data_quality_report.json").write_text(json.dumps(summary, indent=2))
    log.info("Done in %.1fs: %s rows read, %s loaded. Report: reports/data_quality_report.json",
             summary["seconds"], f"{summary['rows_read']:,}", f"{summary['rows_loaded']:,}")
    return summary


def main() -> None:
    p = argparse.ArgumentParser(description="Supply chain KPI ETL pipeline")
    p.add_argument("--csv", type=Path, default=config.RAW_CSV, help="input CSV (DataCo format)")
    p.add_argument("--db-url", default=config.DATABASE_URL, help="SQLAlchemy database URL")
    p.add_argument("--skip-db", action="store_true", help="do not load into the database")
    p.add_argument("--export-csv", action="store_true", help="write star schema CSVs to data/processed/")
    p.add_argument("--max-reject-rate", type=float, default=config.MAX_REJECT_RATE)
    args = p.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s",
                        datefmt="%H:%M:%S")
    run(args.csv, None if args.skip_db else args.db_url, args.export_csv, args.max_reject_rate)


if __name__ == "__main__":
    main()
