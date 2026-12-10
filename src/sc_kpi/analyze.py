"""Read the KPI views and write reports/kpi_summary.md plus 3 charts.

The "facts" section is computed from the data. Use it as the starting
point for your own written findings and recommendations in the README.
"""

from __future__ import annotations

import argparse
import json
import logging

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from sqlalchemy import text  # noqa: E402

from . import config  # noqa: E402
from .load import get_engine  # noqa: E402

log = logging.getLogger("sc_kpi")

BAR = "#257de0"      # one hue: each chart shows a single measure
INK = "#333333"
MUTED = "#6b6b6b"
GRID = "#e7e7e7"


def q(engine, sql: str) -> pd.DataFrame:
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn)


def _style(ax, title: str, note: str | None) -> None:
    ax.set_title(title, loc="left", fontsize=11, color=INK, pad=10)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    ax.set_axisbelow(True)
    if note:
        ax.figure.text(0.01, 0.01, note, fontsize=7.5, color=MUTED, ha="left")


def _hbar(df: pd.DataFrame, label: str, value: str, title: str, path, note: str | None) -> None:
    d = df.sort_values(value)
    fig, ax = plt.subplots(figsize=(6.4, 0.45 * len(d) + 1.3), dpi=150)
    ax.barh(d[label], d[value], color=BAR, height=0.55)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_xlabel("Late deliveries (% of delivered order lines)", color=MUTED, fontsize=9)
    ax.set_xlim(0, 100)
    for y, v in enumerate(d[value]):
        ax.text(v + 1.2, y, f"{v:.1f}%", va="center", fontsize=8.5, color=INK)
    _style(ax, title, note)
    fig.tight_layout(rect=(0, 0.04 if note else 0, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def _line(df: pd.DataFrame, path, note: str | None) -> None:
    fig, ax = plt.subplots(figsize=(6.4, 3.2), dpi=150)
    ax.plot(pd.to_datetime(df["month_start"]), df["on_time_rate_pct"], color=BAR, linewidth=2,
            marker="o", markersize=3.5)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_ylabel("On-time order lines (%)", color=MUTED, fontsize=9)
    lo, hi = df["on_time_rate_pct"].min(), df["on_time_rate_pct"].max()
    ax.set_ylim(max(0, lo - 10), min(100, hi + 10))
    _style(ax, "On-time delivery rate by order month", note)
    fig.autofmt_xdate()
    fig.tight_layout(rect=(0, 0.04 if note else 0, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def _md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    rows = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        rows.append("| " + " | ".join("" if pd.isna(v) else f"{v:,}" if isinstance(v, (int,)) else str(v)
                                      for v in r) + " |")
    return "\n".join(rows)


def run(db_url: str) -> None:
    engine = get_engine(db_url)
    out = config.REPORTS_DIR
    (out / "figures").mkdir(parents=True, exist_ok=True)

    source = ""
    dq_path = out / "data_quality_report.json"
    if dq_path.exists():
        source = json.loads(dq_path.read_text()).get("source_file", "")
    synthetic = "synthetic" in source.lower()
    note = "SYNTHETIC TEST DATA - not real results" if synthetic else "Source: DataCo Smart Supply Chain dataset (Kaggle)"

    overall = q(engine, "SELECT * FROM vw_kpi_overall").iloc[0]
    monthly = q(engine, "SELECT * FROM vw_kpi_monthly ORDER BY month_start")
    modes = q(engine, "SELECT * FROM vw_kpi_shipping_mode ORDER BY late_rate_pct DESC")
    regions = q(engine, "SELECT * FROM vw_kpi_region ORDER BY late_rate_rank")
    markets = q(engine, """
        SELECT market, SUM(delivered_lines) AS delivered_lines,
               ROUND(100.0 * SUM(late_lines) / NULLIF(SUM(delivered_lines), 0), 2) AS late_rate_pct
        FROM vw_kpi_region GROUP BY market ORDER BY late_rate_pct DESC""")
    cats = q(engine, "SELECT * FROM vw_late_by_category ORDER BY late_lines DESC LIMIT 10")

    _line(monthly, out / "figures" / "on_time_rate_monthly.png", note)
    _hbar(modes, "shipping_mode", "late_rate_pct", "Late deliveries by shipping mode",
          out / "figures" / "late_rate_by_shipping_mode.png", note)
    _hbar(markets, "market", "late_rate_pct", "Late deliveries by market",
          out / "figures" / "late_rate_by_market.png", note)

    worst_mode, best_mode = modes.iloc[0], modes.iloc[-1]
    big_regions = regions[regions["delivered_lines"] >= regions["delivered_lines"].median()]
    worst_region = big_regions.sort_values("late_rate_pct", ascending=False).iloc[0]
    top3_share = cats.head(3)["late_lines"].sum() / max(cats["late_lines"].sum(), 1) * 100
    full_months = monthly.iloc[1:-1] if len(monthly) > 3 else monthly
    best_month = full_months.loc[full_months["on_time_rate_pct"].idxmax()]
    worst_month = full_months.loc[full_months["on_time_rate_pct"].idxmin()]

    facts = [
        f"Overall on-time rate is **{overall.on_time_rate_pct}%**; late rate is **{overall.late_rate_pct}%** "
        f"of {int(overall.delivered_lines):,} delivered order lines.",
        f"On average, shipments take **{overall.avg_real_days} days** against **{overall.avg_scheduled_days}** "
        f"scheduled (gap **{overall.avg_lead_time_gap_days:+} days**).",
        f"**{worst_mode.shipping_mode}** has the highest late rate (**{worst_mode.late_rate_pct}%**, "
        f"avg gap {worst_mode.avg_lead_time_gap_days:+} days); **{best_mode.shipping_mode}** has the lowest "
        f"(**{best_mode.late_rate_pct}%**).",
        f"Among higher-volume regions, **{worst_region.order_region}** ({worst_region.market}) is worst at "
        f"**{worst_region.late_rate_pct}%** late.",
        f"The top 3 product categories account for **{top3_share:.1f}%** of late lines within the top 10 categories.",
        f"Best full month: {pd.to_datetime(best_month.month_start):%b %Y} ({best_month.on_time_rate_pct}% on time); "
        f"worst: {pd.to_datetime(worst_month.month_start):%b %Y} ({worst_month.on_time_rate_pct}%).",
        f"{overall.cancel_rate_pct}% of order lines were cancelled (excluded from delivery KPIs).",
    ]

    md = [
        "# KPI summary",
        "",
        f"> **WARNING: generated from synthetic test data ({source}). These numbers are not real findings.**"
        if synthetic else f"_Source: {source}_",
        "",
        "## Facts computed from the data",
        *[f"- {f}" for f in facts],
        "",
        "## Shipping mode", _md_table(modes), "",
        "## Market", _md_table(markets), "",
        "## Top 10 regions by late rate", _md_table(regions.head(10)), "",
        "## Product categories with most late lines", _md_table(cats), "",
        "## Charts",
        "![On-time rate](figures/on_time_rate_monthly.png)",
        "![By shipping mode](figures/late_rate_by_shipping_mode.png)",
        "![By market](figures/late_rate_by_market.png)",
        "",
    ]
    (out / "kpi_summary.md").write_text("\n".join(md), encoding="utf-8")
    log.info("Wrote reports/kpi_summary.md and 3 charts in reports/figures/")
    for f in facts:
        log.info("FACT: %s", f.replace("**", ""))


def main() -> None:
    p = argparse.ArgumentParser(description="Write KPI summary and charts from the database")
    p.add_argument("--db-url", default=config.DATABASE_URL)
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    run(args.db_url)


if __name__ == "__main__":
    main()
