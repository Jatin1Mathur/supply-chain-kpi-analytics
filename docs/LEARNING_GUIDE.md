# Learning guide: build it, understand it, explain it

Goal: by the interview you can **run** this project, **explain every file**, and **answer
follow-up questions** without reading notes. Do the steps in order; tick them off.

---

## Plan (about 5 days, 2–3 hours per day)

### Day 1 – Set up and run it
- [ ] Install Python 3.11+, Git, Docker Desktop, VS Code. (Windows: also Power BI Desktop.)
- [ ] Create the empty repo **`supply-chain-kpi-analytics`** on GitHub (public), copy these files in, first commit.
- [ ] Follow the README Quickstart with the **synthetic sample** first. Get `pytest` green.
- [ ] Download the real DataCo CSV from Kaggle into `data/raw/`, run `sc-kpi-etl --export-csv` and `sc-kpi-analyze`.
- [ ] Open `reports/kpi_summary.md`. Write down the 3 numbers that surprise you most.

### Day 2 – Understand the Python ETL
Read the files in this order and answer the questions in your own words (write them down):
- [ ] `extract.py`: why read everything as text (`dtype=str`)? Why select columns here?
- [ ] `transform.py`: what does `errors="coerce"` do? What is the *grain* of the fact table?
- [ ] `validate.py`: difference between a critical and a warning rule? Why a 1 % limit?
- [ ] `load.py`: why one transaction? Why `COPY` instead of `INSERT`?
- [ ] Break something on purpose: set a quantity to 0 for 5,000 rows in a copy of the CSV and run again. See the pipeline stop.

### Day 3 – SQL
- [ ] Connect with DBeaver or pgAdmin (`localhost:5432`, `sc_user` / `sc_pass`).
- [ ] Run every query in `sql/03_analysis_queries.sql`; change each one slightly (other filter, other grouping).
- [ ] Rewrite `vw_kpi_shipping_mode` yourself **without looking**, then compare.
- [ ] Write 3 new queries yourself, e.g. *late rate per customer segment*, *average profit of late vs on-time lines per market*, *3-month moving average of on-time rate* (`AVG(...) OVER (ORDER BY month_start ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)`).

### Day 4 – Power BI
- [ ] Follow `powerbi/POWERBI_BUILD_GUIDE.md` completely.
- [ ] Check: your **On-Time Rate %** card = `on_time_rate_pct` in `vw_kpi_overall`. If not, find out why.
- [ ] Save `.pbix`, screenshots, and PDF export.

### Day 5 – Findings, README, practise talking
- [ ] Fill **Key findings** and **Recommendations** in the README (template below).
- [ ] Pin the repo on your GitHub profile; set the repo description and topics (`sql`, `python`, `power-bi`, `supply-chain`, `etl`).
- [ ] Practise the 60-second pitch out loud 5 times. Then answer the interview questions below out loud.

---

## Core concepts in plain words

**ETL (Extract, Transform, Load).** Take data from a source, clean and reshape it, put it where reports can use it.
Here: CSV → pandas → PostgreSQL.

**Data validation.** Rules that every row must pass. Broken rows are put aside (*quarantine*) instead of silently
breaking the dashboard. A limit (1 %) stops the run if something is badly wrong with the source.

**Star schema.** One **fact** table with the numbers (one row per order line) and **dimension** tables that describe
them (date, product, customer, region, shipping mode). Why: simple joins, fast filtering, and exactly how Power BI
wants its data.

**Grain.** What one row in the fact table means. Here: one order line. Always say the grain first when you explain a model.

**Surrogate key.** An artificial ID made by the ETL (e.g. `geo_key`) when the source has no single good key for a dimension.

**CTE (`WITH ... AS`).** A named sub-query. It makes long SQL readable step by step.

**Window function.** A calculation across related rows *without* collapsing them into one row.
`LAG` = value from the previous row (month-over-month), `RANK` = position, `SUM(...) OVER (ORDER BY ...)` = running total.

**`FILTER (WHERE ...)`.** PostgreSQL shortcut to count or average only some rows inside one `GROUP BY`.

**DAX `CALCULATE`.** The most important DAX function: computes a measure under a changed filter.
`CALCULATE([Order Lines], fact_order_line[is_late] = TRUE())` = count of lines, but only the late ones.

**Filter context.** Every visual cell in Power BI filters the data (e.g. "Europe, First Class"). Measures are
recalculated for each cell. That is why one measure works in cards, charts and matrices.

**Time intelligence.** DAX functions like `DATEADD`, `TOTALYTD`. They need a complete date table marked as a date table.

---

## How to write the findings and recommendations
Use the numbers in `reports/kpi_summary.md` (real dataset only).

**Finding pattern:** *[Metric] is [number] for [segment], compared with [number] overall.*

**Recommendation pattern:** *[What you saw] → [what the team should do] → [which KPI shows whether it worked].*

Example of the format (replace with your real numbers):
> *First Class misses its promised shipping time on X % of order lines, against Y % overall →
> review the 1-day promise or the carrier/cut-off time for First Class →
> track First Class late rate monthly on page 2.*

Write 3 of them. Keep each to 2 lines. Being concrete matters more than sounding clever.

---

## 60-second pitch (adapt to your words)
> "I wanted to practise the kind of reporting a distribution team uses, so I built an end-to-end KPI project on a
> public supply chain dataset with about 180,000 order lines. A Python pipeline extracts the raw file, checks every
> row against data-quality rules (bad rows go to a quarantine file, and the run stops if more than 1 % fail), and
> loads a star schema into PostgreSQL. SQL views calculate on-time delivery, lead-time gap and late rates by
> shipping mode and region, and a three-page Power BI dashboard shows them with drill-downs. The main thing I found
> was [your top finding]. From that I wrote three recommendations, each tied to a KPI the team could track."

---

## Interview questions to practise (with model answers)

**1. Why a star schema and not one big table?**
Smaller, cleaner model; dimensions are stored once; filters on product or region are fast; Power BI's engine is built
for it; and KPIs are defined once on the fact table and work for every dimension.

**2. How do you define "on time"? What about cancelled orders?**
On time = real shipping days ≤ scheduled days. Cancelled lines are excluded from the denominator, otherwise they
would make the rate look better or worse without anything being shipped.

**3. What happens if the source file has bad data?**
Critical problems (missing IDs, unreadable dates, negative days, quantity ≤ 0) → row goes to quarantine and is
counted. Warnings are counted but kept. If more than 1 % fail critical rules the load stops, so the dashboard never
shows silently wrong numbers.

**4. How do you know SQL and Power BI show the same numbers?**
The KPI definitions are identical in `02_kpi_views.sql` and the DAX file, and I compared the card values with
`vw_kpi_overall`. They match.

**5. Difference between `WHERE` and `HAVING`?**
`WHERE` filters rows before grouping; `HAVING` filters groups after aggregation (e.g. regions with more than 1,000 lines).

**6. `RANK` vs `ROW_NUMBER` vs `DENSE_RANK`?**
With ties: `ROW_NUMBER` gives 1,2,3; `RANK` gives 1,1,3; `DENSE_RANK` gives 1,1,2.

**7. What is the difference between a calculated column and a measure in Power BI?**
A calculated column is computed once per row at refresh and stored; a measure is computed at query time for the
current filter context. Use measures for KPIs and ratios.

**8. Why is `DIVIDE` better than `/` in DAX?**
It returns blank (or an alternative) instead of an error when the denominator is zero.

**9. How would you run this every day in a company?**
Schedule the ETL (cron, Windows Task Scheduler, Airflow or Azure Data Factory), switch to incremental loads
(only new orders since the last run), publish the report to Power BI Service with scheduled refresh via a gateway,
and alert when data-quality checks fail.

**10. Which supply chain KPIs would you add with more data?**
OTIF (on time **in full**: needs ordered vs delivered quantity), fill rate, order cycle time (order → delivery),
warehouse throughput (lines picked per hour), inventory turnover, cost per shipment, return rate.

**11. What would you do differently / what are the limits?**
The dataset is a public teaching dataset, so it may not behave like a real company's data; it has shipping days but not delivery to the customer door,
and there are no costs per carrier, so recommendations stay at "where to look first". In a real job I would
check definitions with the operations team before trusting the KPIs.

**12. Why remove personal data?**
The analysis does not need names or e-mails. Not loading them follows GDPR data minimisation and reduces risk.
